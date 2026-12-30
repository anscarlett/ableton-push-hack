# Loads the namespaces. One that fails to load is logged and left out; the rest
# still run. No Live imports.

import importlib

NAMES = ("transport", "browser", "notes", "listen", "arrangement", "debug",
         "track", "session", "device", "clip", "modes")


def register_all(registry):
    """Register every namespace. Returns the names that failed."""
    failed = []
    for name in NAMES:
        before = registry.save()
        try:
            importlib.import_module("." + name, __name__).register(registry)
        except Exception as e:
            registry.restore(before)  # all of a namespace or nothing
            failed.append(name)
            registry.log("PushHack: namespace %s not loaded: %r" % (name, e))
    return failed
