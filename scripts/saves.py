#!/usr/bin/env python3
"""Wii Sports Resort save tool for Linux and the command line.

Where the saves live is the pinned runtime's own rule (recomp/runtime/main.c
use_folders_beside): WII_RECOMP_SAVES if set and non-empty, else the "saves" folder beside
wii-recomp -- play/saves for the build. Inside it the runtime writes the Wii paths as
folders (/title/00010000/524d4b45/data/saveA.bin -> <saves>/title/.../saveA.bin). Backups
live beside the saves folder in <play>/save-backups/<yyyyMMdd-HHmmss>-<reason>/, each a copy
of the saves tree in saves/ plus a backup.txt manifest. The Windows PowerShell twin is
Saves.ps1 and writes the same folders and manifest.

Every operation that changes the live save first backs it up and checks the copy against
the original; nothing is deleted before that copy exists on disk.

Usage: saves.py [--play DIR] list | backup [LABEL] | restore ID | fresh | prepare current|fresh|ID
"""
import os
import shutil
import sys
from datetime import datetime


def play_folder(explicit):
    if explicit:
        return os.path.abspath(explicit)
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.exists(os.path.join(here, "wii-recomp")) or os.path.exists(os.path.join(here, "wii-recomp.exe")):
        return here
    return os.path.join(os.path.dirname(here), "play")


def saves_folder(play):
    chosen = os.environ.get("WII_RECOMP_SAVES", "").strip()
    if chosen:
        return chosen
    return os.path.join(play, "saves")


def tree_files(folder):
    """Relative path (forward slashes) -> (size, mtime), skipping the runtime's
    half-written .part files (files_write_whole in files.c)."""
    found = {}
    if not os.path.isdir(folder):
        return found
    for root, _dirs, files in os.walk(folder):
        for name in files:
            if name.endswith(".part"):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, folder).replace(os.sep, "/")
            try:
                info = os.stat(full)
            except OSError:
                continue
            found[rel] = (info.st_size, info.st_mtime)
    return found


def summary(folder):
    files = tree_files(folder)
    total = sum(size for size, _ in files.values())
    newest = max((mtime for _, mtime in files.values()), default=None)
    return {"exists": os.path.isdir(folder), "files": files, "count": len(files), "bytes": total, "newest": newest}


def same_tree(a, b):
    fa, fb = tree_files(a), tree_files(b)
    if set(fa) != set(fb):
        return False
    return all(fa[rel][0] == fb[rel][0] for rel in fa)


def copy_tree(source, target):
    os.makedirs(target, exist_ok=True)
    if not os.path.isdir(source):
        return
    for rel in tree_files(source):
        src = os.path.join(source, *rel.split("/"))
        dst = os.path.join(target, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)


def backup(play, reason="manual"):
    saves = saves_folder(play)
    state = summary(saves)
    if not state["exists"] or state["count"] == 0:
        return ""
    root = os.path.join(play, "save-backups")
    os.makedirs(root, exist_ok=True)
    label = "".join(ch if (ch.isascii() and ch.isalnum()) else "-" for ch in reason.lower()).strip("-") or "backup"
    label = "-".join(part for part in label.split("-") if part)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_id = stamp + "-" + label
    n = 2
    while os.path.exists(os.path.join(root, backup_id)):
        backup_id = stamp + "-" + label + "-" + str(n)
        n += 1
    temp = os.path.join(root, ".tmp-" + backup_id)
    target = os.path.join(temp, "saves")
    if os.path.exists(temp):
        shutil.rmtree(temp)
    copy_tree(saves, target)
    if not same_tree(saves, target):
        shutil.rmtree(temp, ignore_errors=True)
        raise RuntimeError("Backing up the save failed: the copy didn't match. Nothing was changed.")
    copied = summary(target)
    manifest = [
        "Wii Sports Resort save backup",
        "created: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "reason: " + reason,
        "files: " + str(copied["count"]),
        "bytes: " + str(copied["bytes"]),
        "saves folder: " + saves,
    ]
    with open(os.path.join(temp, "backup.txt"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(manifest) + "\n")
    os.rename(temp, os.path.join(root, backup_id))
    return backup_id


def backups(play):
    root = os.path.join(play, "save-backups")
    found = []
    if not os.path.isdir(root):
        return found
    for name in os.listdir(root):
        folder = os.path.join(root, name, "saves")
        if name.startswith(".tmp-") or not os.path.isdir(folder):
            continue
        state = summary(folder)
        reason, created = "", os.path.getmtime(os.path.join(root, name))
        manifest = os.path.join(root, name, "backup.txt")
        if os.path.isfile(manifest):
            with open(manifest, "r", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    line = line.strip()
                    if line.startswith("created: "):
                        try:
                            created = datetime.strptime(line[9:].strip(), "%Y-%m-%d %H:%M:%S").timestamp()
                        except ValueError:
                            pass
                    elif line.startswith("reason: "):
                        reason = line[8:].strip()
        found.append({"id": name, "created": created, "reason": reason, "count": state["count"], "bytes": state["bytes"]})
    found.sort(key=lambda b: (b["created"], b["id"]), reverse=True)
    return found


def restore(play, backup_id):
    root = os.path.join(play, "save-backups")
    backup_saves = os.path.join(root, backup_id, "saves")
    if not os.path.isdir(backup_saves):
        raise RuntimeError("There is no backup called '%s'." % backup_id)
    saves = saves_folder(play)
    safety = backup(play, "before-restore-" + backup_id)
    stage = saves + ".restore-tmp"
    if os.path.exists(stage):
        shutil.rmtree(stage)
    copy_tree(backup_saves, stage)
    if not same_tree(backup_saves, stage):
        shutil.rmtree(stage, ignore_errors=True)
        raise RuntimeError("Restoring '%s' failed: the copied save didn't match the backup. The current save is untouched." % backup_id)
    old = saves + ".old"
    if os.path.exists(old):
        shutil.rmtree(old)
    if os.path.exists(saves):
        os.rename(saves, old)
    try:
        os.rename(stage, saves)
    except OSError:
        if os.path.exists(old):
            os.rename(old, saves)
        raise
    if os.path.exists(old):
        shutil.rmtree(old)
    return safety


def fresh(play):
    saves = saves_folder(play)
    safety = backup(play, "before-fresh")
    if os.path.exists(saves):
        shutil.rmtree(saves)
    os.makedirs(saves)
    return safety


def prepare(play, choice):
    if not choice or choice == "current":
        return ""
    if choice == "fresh":
        return fresh(play)
    if choice.startswith("backup:"):
        choice = choice[7:]
    return restore(play, choice)


def show(play):
    saves = saves_folder(play)
    state = summary(saves)
    if not state["exists"] or state["count"] == 0:
        print("Save data: none yet (the game makes it on its first start).")
        print("Saves folder: " + saves)
    else:
        newest = datetime.fromtimestamp(state["newest"]).strftime("%Y-%m-%d %H:%M:%S") if state["newest"] else "?"
        print("Save data: %d files, %d bytes, newest %s" % (state["count"], state["bytes"], newest))
        print("Saves folder: " + saves)
        for rel in sorted(state["files"]):
            size, mtime = state["files"][rel]
            when = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
            print("  %s  %d bytes  %s" % (rel, size, when))
    found = backups(play)
    print("Backups: %d" % len(found))
    for b in found:
        when = datetime.fromtimestamp(b["created"]).strftime("%Y-%m-%d %H:%M:%S")
        print("  %s  %s  %d files  %d bytes  %s" % (b["id"], when, b["count"], b["bytes"], b["reason"]))


def main(argv):
    play_arg, rest = None, []
    i = 0
    while i < len(argv):
        if argv[i] == "--play" and i + 1 < len(argv):
            play_arg = argv[i + 1]
            i += 2
            continue
        rest.append(argv[i])
        i += 1
    play = play_folder(play_arg)
    command = rest[0] if rest else "list"
    if command == "list":
        show(play)
    elif command == "backup":
        backup_id = backup(play, rest[1] if len(rest) > 1 else "manual")
        print("BACKUP " + backup_id if backup_id else "BACKUP none (no save files yet)")
    elif command == "restore":
        if len(rest) < 2:
            raise SystemExit("usage: saves.py restore ID")
        safety = restore(play, rest[1])
        print("RESTORED %s (safety %s)" % (rest[1], safety))
    elif command == "fresh":
        safety = fresh(play)
        print("FRESH (safety %s)" % safety)
    elif command == "prepare":
        choice = rest[1] if len(rest) > 1 else "current"
        safety = prepare(play, choice)
        print("PREPARED %s (safety %s)" % (choice, safety))
    else:
        raise SystemExit(__doc__.strip().splitlines()[-1])


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except RuntimeError as error:
        raise SystemExit("saves: " + str(error))
