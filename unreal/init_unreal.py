# SPDX-License-Identifier: MIT
# UE Pipeline Helper - editor startup script.
# Version: 1.0.1
#
# Installation:
#   1. Copy BOTH this file and texture_binder.py into <Project>/Content/Python/
#   2. Restart the Unreal Editor once.
#
# How it works:
#   - Records the folder path whenever a new asset is imported
#   - Waits 2 seconds after the last import event (settle time)
#   - Then fixes all Phong-parented MIs in those folders so textures are fully imported first

import unreal
import time

_folders_to_fix = set()
_last_import_time = 0.0
_tick_handle = None
SETTLE_SECONDS = 2.0  # seconds to wait after the last import event before running fixes


def _process_tick(delta_seconds):
    global _folders_to_fix, _tick_handle, _last_import_time

    if not _folders_to_fix:
        if _tick_handle is not None:
            try:
                unreal.unregister_slate_post_tick_callback(_tick_handle)
            except Exception:
                pass
            _tick_handle = None
        return

    # Wait for the import wave to settle before processing
    if time.time() - _last_import_time < SETTLE_SECONDS:
        return

    folders = list(_folders_to_fix)
    _folders_to_fix.clear()

    for folder in folders:
        try:
            unreal.log("[UE Pipeline] Auto-fixing folder: " + folder)
            count = texture_binder.fix_all_phong_mis_in_folder(
                folder=folder,
                textures_folder=folder,  # recursive search includes Textures/ subfolders
            )
            if count > 0:
                unreal.log("[UE Pipeline] " + str(count) + " texture(s) bound in: " + folder)
        except Exception as exc:
            unreal.log_warning("[UE Pipeline] Auto-fix error in folder " + folder + ": " + str(exc))


def _on_asset_added(asset_data):
    global _folders_to_fix, _tick_handle, _last_import_time

    try:
        path = str(asset_data.object_path)
        # /Game/Assets/Shadow_Shape/Shadow_Shape -> /Game/Assets/Shadow_Shape
        folder = path.rsplit("/", 1)[0]

        # Skip built-in Engine and Editor assets
        if folder.startswith("/Engine") or folder.startswith("/Script"):
            return

        _folders_to_fix.add(folder)
        _last_import_time = time.time()

        # Register the tick callback if not already running
        if _tick_handle is None:
            _tick_handle = unreal.register_slate_post_tick_callback(_process_tick)

    except Exception as exc:
        unreal.log_warning("[UE Pipeline] on_asset_added error: " + str(exc))


try:
    import texture_binder

    texture_binder.register_menus()

    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    ar.on_asset_added.add_callable(_on_asset_added)

    unreal.log("[UE Pipeline] Ready — auto Phong fix active (2 s settle delay).")

except Exception as exc:
    unreal.log_warning("[UE Pipeline] Startup error: " + str(exc))
