"""Non-overwriting desktop exports."""

def save_version(path, content):
    from itertools import count
    for n in count(1):
        candidate = path if n == 1 else path.with_stem(f"{path.stem}_v{n}")
        try:
            handle = candidate.open("xb")
        except FileExistsError:
            continue
        try:
            with handle:
                handle.write(content)
        except OSError:
            candidate.unlink(missing_ok=True)
            raise
        return candidate
