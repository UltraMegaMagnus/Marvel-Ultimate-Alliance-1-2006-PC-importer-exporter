"""Stable Blender aliases for duplicate engine bone names."""
def aliases(names):
    names = [name or "bone%d" % i for i,name in enumerate(names)]
    reserved, used, result = set(names), set(), []
    for name in names:
        alias, n = name, 1
        if alias in used:
            while True:
                alias = "%s.%03d" % (name,n)
                n += 1
                if alias not in used and alias not in reserved:
                    break
        used.add(alias)
        result.append(alias)
    return result
