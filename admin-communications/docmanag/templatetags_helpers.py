def file_label(f):
    return str(f.files.name or "").replace("\\", "/").rsplit("/", 1)[-1]
