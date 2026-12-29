"""Which module owns each name that Framey shares, and what `use` checks in each module."""

# Read as `host.NAME` everywhere. A module is loaded at the first use of one of its names.
LENT = {
    name: module
    for module, names in {
        "fy_cdp": "WS tabs cdp_owner_ok close_writer overlay_key MAX_MSG",
        "fy_frontend": (
            "js trusted_input ICON_DEFAULT Main prelude panel_js wanted_parts absent_parts parse_check leave_out replay plugin_args "
            "load_plugin page_reload main_code bar_code"
        ),
        "fy_access": (
            "SCOPED NOAUTH decky_managed runtime_allows may_load enabled backend_admitted "
            "invalidate_callers steam_revoke_targets caller_identity steam_caller "
            "steam_target_allowed same drop_tok new_tok page_root_ok request authorize "
            "backend_ok"
        ),
        "fy_surface": (
            "EVENT show_card draw_card attached send send_main call_core panel_overlay_url ui_name ui_sender "
            "capture_panel_state launcher_width start_surface_watches "
            "switch_panel_surface panel_session_lost ui_panel_visibility "
            "panel_route_allowed ui_panel_route panel refresh sync_watches events_ready "
            "flush event_context emit_all notify_page progress badge_n push_badge"
        ),
        "fy_session": (
            "REPLY BIND RUN DISPOSE WIPE WIPE_BAR WIPES cleanup_request session _surface_session retire_surface watch"
        ),
        "fy_install": (
            "claim remove discard tree_copy priv root_ok trusted marker real pending held "
            "restore_ready restore fix_identity stage_swap recover_plugins guard vet "
            "unpack addr_check pin install install_zip add_from_store uninstall"
        ),
        "fy_github": "api api_json latest release",
        "fy_diag": "log_tail",
        "fy_way_in": "page_absent no_place open_inside launcher",
        "fy_startup": "name_lost_files start_optional start_parts down",
        "fy_jobs": (
            "rand mark_current probe rel_probe explained look update_event after_update "
            "maint_run maint_spawn do_check do_update do_finish do_retry do_rollback"
        ),
        "fy_calls": (
            "EDIT UPDATED RELOAD PAGE_FORBIDDEN BUSY OWNER LOCKED DEV_OFF JOBS "
            "mark report reload_one info delegate resync settled core run"
        ),
        "fy_backends": (
            "sup backend backend_check backend_runtime decky_runtime_stop "
            "refresh_decky_surfaces decky_runtime_start load_backends drop reload"
        ),
        "fy_plugins": (
            "valid manifest manifests catalog plugin_dir dirs snapshot_settings "
            "drop_snapshot restore_snapshot purge installed source compat gate version_of "
            "vkey ZERO gh platform_name PLATFORM NAME RESERVED_IDS ok_id"
        ),
        "fy_config": (
            "conf_file trust overlay settings unreadable settings_state save pref safe "
            "isolation dev_on module_state set_module_state forget"
        ),
    }.items()
    for name in names.split()
}

# Names other parts rely on. A module without them counts as broken.
REQUIRED = {
    "fy_core_layout": ("core_files",),
    "fy_state": (
        "load",
        "save",
        "PREF_F",
        "module_state",
        "set_module_state",
        "forget_module",
        "StateError",
    ),
    "fy_supervisor": ("Supervisor", "BackendError"),
    "fy_updates": ("Updates",),
    "fy_unfinished_install": (
        "bring_back",
        "finish_resets",
        "part_ways",
        "trade_places",
        "tell",
    ),
    "fy_catalog": ("METHODS",),
    "fy_report": ("METHODS",),
    "fy_browser": ("METHODS", "shutdown"),
    "fy_steam": ("METHODS", "invalidate", "invalidate_targets", "shutdown"),
    "fy_decky_runtime": ("METHODS", "allowed", "status", "shutdown"),
    "fy_panel": ("METHODS", "get"),
    "fy_iso": ("mode", "Iso", "wanted"),
    "fy_store": (
        "dirs",
        "purge",
        "discard_held",
        "snapshot_settings",
        "drop_snapshot",
        "restore_snapshot",
        "Log",
        "read_locale",
        "clean_tmp",
    ),
    "fy_fetch": ("fetch", "tracked", "read_body"),
    "fy_net": ("hostcall", "sync_disk", "_target", "_resolve", "_connect"),
    "fy_pkg": ("decide", "parse_version", "identity", "write_identity", "replace_guard"),
    "fy_files": ("roots", "hostcall"),
    "fy_protected": ("update", "settle", "run_helper"),
    "fy_media": ("get", "hostcall"),
    "fy_maint": ("background", "check_all"),
    "fy_targets": ("target_add", "target_remove", "get"),
    "fy_dev": ("get", "shutdown"),
    "fy_rescue": ("run", "draw", "answer", "partly"),
}
