"""Which module owns each name that Framey shares, and what `use` checks in each module."""

# Read as `host.NAME` everywhere. A module is loaded at the first use of one of its names.
LENT = {
    name: module
    for module, names in {
        "fy_cdp": "WS tabs cdp_owner_ok close_writer overlay_key MAX_MSG",
        "fy_frontend": (
            "PANEL_JS js trusted_input ICON_DEFAULT Main prelude panel_js wanted_parts absent_parts parse_check leave_out replay plugin_args "
            "load_plugin page_reload pages_reload page_state main_code bar_code plugins_start FAMILIES send_family send_part "
            "spoken spoken_all bar_words"
        ),
        "fy_access": (
            "SCOPED NOAUTH decky_managed waits runtime_allows may_load enabled backend_admitted "
            "invalidate_callers renew_caller steam_revoke_targets caller_identity steam_caller "
            "steam_target_allowed same drop_tok new_tok page_root_ok payload_max request authorize "
            "backend_ok"
        ),
        "fy_surface": (
            "EVENT show_card draw_card attached send send_main call_core panel_overlay_url ui_name ui_sender "
            "capture_panel_state open_plugin launcher_width only_framey start_surface_watches "
            "switch_panel_surface panel_session_lost ui_panel_visibility "
            "panel_route_allowed ui_panel_route panel refresh sync_watches events_ready tell_page switched "
            "flush event_context emit_all notify_page say_note note_read progress badge_n push_badge"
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
        "fy_setup": "read_setup",
        "fy_headset": "headset_changed",
        "fy_old_service": "more_memory",
        "fy_first_minute": "remove_went_back",
        "fy_protected": "SUDO ENV ETC KEYGEN PRINCIPAL HOSTS NOSETUP",
        "fy_startup": "flush_install name_lost_files start_optional start_parts down",
        "fy_jobs": (
            "rand mark_current probe rel_probe explained look update_event after_update "
            "maint_run maint_spawn do_check do_update do_finish do_retry do_rollback"
        ),
        "fy_calls": (
            "EDIT UPDATED RELOAD PAGE_FORBIDDEN BUSY OWNER LOCKED DEV_OFF JOBS restarting before_restart "
            "page_place mark report reload_one info delegate resync settled core run bring_card_back"
        ),
        "fy_backends": (
            "sup backend backend_check backend_runtime backend_before decky_runtime_stop "
            "refresh_decky_surfaces decky_runtime_start load_backends load_backend drop reload"
        ),
        "fy_plugins": (
            "valid guest manifest for_1_0 manifests catalog plugin_dir dirs snapshot_settings "
            "drop_snapshot restore_snapshot purge installed source compat gate version_of "
            "vkey ZERO gh platform_name PLATFORM NAME RESERVED_IDS ok_id name_taken"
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
    "fy_startup": ("reads_whole", "name_damaged", "name_damaged_parts"),
    "fy_backends": ("program_whole",),
    "fy_worker": ("main",),
    "fy_sdk": ("build",),
    "fy_updates": ("Updates", "shared"),
    "fy_unfinished_install": (
        "bring_back",
        "finish_resets",
        "part_ways",
        "trade_places",
        "tell",
    ),
    "fy_app_lock": ("held",),
    "fy_inside": ("end",),
    "fy_inspector": ("METHODS", "is_on", "end"),
    "fy_react_tools": ("READY", "turn_on", "turn_off", "is_on", "unsaid"),
    "fy_old_service": ("more_memory", "released", "at_once"),
    "fy_first_minute": ("went_back", "ended", "before_page", "leave_page", "remove_went_back"),
    "fy_from_first": ("whole", "lay_beside", "VERSION"),
    "fy_way_out": (
        "SAME",
        "opened",
        "same",
        "answered",
        "ended",
        "starting",
        "forget",
        "breaks",
        "whom",
        "why_off",
        "tell",
        "on_icon",
    ),
    "fy_catalog": ("METHODS",),
    "fy_language": ("script", "said", "METHODS"),
    "fy_report": ("METHODS", "browse"),
    "fy_browser": ("METHODS", "shutdown"),
    "fy_early": ("METHODS", "want", "forget", "used", "why", "works", "shutdown"),
    "fy_rooms": (
        "waits",
        "question",
        "forget_yes",
        "leave",
        "follow",
        "hearing",
        "in_page",
        "draw_anew",
        "settled",
        "shutdown",
    ),
    "fy_steam": ("METHODS", "invalidate", "invalidate_targets", "shutdown"),
    "fy_steam_places": ("METHODS", "check", "open_place", "own_page"),
    "fy_links": ("in_steam",),
    "fy_remote": ("METHODS",),
    "fy_admin_window": ("METHODS", "card", "go_on", "followed", "own_service", "gone"),
    "fy_receipts": ("read_receipt",),
    "fy_steam_messages": (
        "METHODS",
        "hostcall",
        "asked",
        "turned_off",
        "again",
        "take_out",
    ),
    "fy_steam_news": ("METHODS", "shutdown"),
    "fy_message_box": (
        "new",
        "keep",
        "pressed",
        "heard",
        "put_back",
        "tell",
        "has_any",
        "forget",
    ),
    "fy_headset": ("METHODS", "hostcall", "headset_changed", "invalidate", "shutdown"),
    "fy_headset_ear": ("Ear",),
    "fy_system_bus": ("Bus", "Refused"),
    "fy_decky_runtime": ("METHODS", "allowed", "status", "shutdown"),
    "fy_panel": ("METHODS", "get"),
    "fy_panel_window": ("Failure", "Window", "steam_answers"),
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
    "fy_pkg": (
        "decide",
        "parse_version",
        "identity",
        "write_identity",
        "replace_guard",
        "zip_list_ok",
    ),
    "fy_files": ("roots", "hostcall", "picked"),
    "fy_reach": ("of", "hold", "Unreachable"),
    "fy_picked": ("METHODS", "of", "is_root", "listing", "place", "own", "has_any"),
    "fy_choose": ("METHODS",),
    "fy_protected": ("update", "settle", "run_helper"),
    "fy_media": ("get", "hostcall"),
    "fy_pictures": ("METHODS", "icon_problem", "drawn", "forget"),
    "fy_maint": ("background", "check_all"),
    "fy_targets": ("target_add", "target_remove", "get"),
    "fy_dev": ("get", "shutdown"),
    "fy_doubt": ("could_help", "pressed", "about_steam", "put_away"),
    "fy_card_search": ("find", "go_on"),
    "fy_steam_error": (
        "look",
        "loaded_again",
        "card",
        "act",
        "put_away",
        "asked_for",
        "say_removed",
    ),
    "fy_card_update": (
        "broke",
        "known",
        "find",
        "bring",
        "begin",
        "ended",
        "unfinished",
        "stays_off",
        "changed_since",
        "go_on",
    ),
    "fy_home_net": ("Home", "Unknown", "NoWay", "of_a_home"),
    "fy_home_search": ("search",),
    "fy_devices": ("of", "Refused", "place_ok"),
    "fy_home_ask": ("METHODS", "declared"),
    "fy_home_fetch": ("way",),
    "fy_download": ("of", "clear_all", "METHODS"),
    "fy_progress": ("News", "shown"),
    "fy_work": ("METHODS", "of"),
    "fy_large": ("way", "request"),
    "fy_pieces": ("of",),
    "fy_turns": ("Turns",),
    "fy_guest": ("METHODS", "stop", "run", "watch"),
    "fy_own": ("METHODS",),
    "fy_plugin_names": ("METHODS",),
    "fy_place": ("of_page", "of_program"),
    "fy_starters": ("cards", "read", "write"),
    "fy_switches": ("METHODS", "switch"),
    "fy_reopen": (
        "METHODS",
        "wish",
        "own_page",
        "before_restart",
        "again",
        "lost",
        "pressed",
        "page",
        "shown",
    ),
    "fy_rescue": ("run", "run_until", "draw", "answer", "go_back", "partly", "readable"),
}
