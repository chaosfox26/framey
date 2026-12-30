import js from "@eslint/js";
import globals from "globals";

export default [
	{
		files: ["*.mjs"],
		languageOptions: { sourceType: "module", globals: globals.node },
		rules: js.configs.recommended.rules,
	},
	{
		files: ["*.js", "compat/*.js", "decky_runtime/**/*.js", "examples/*/*.js", "modules/*/*.js"],
		languageOptions: {
			ecmaVersion: 2022,
			sourceType: "script",
			globals: {
				...globals.browser,
				__FY: "readonly",
				__fyt: "readonly",
				__trusted: "readonly",
				__byPerson: "readonly",
				Framey: "readonly",
				FY_ICON_URL: "readonly",
			},
		},
		rules: {
			...js.configs.recommended.rules,
			"no-useless-return": "error",
			"no-unused-vars": ["error", { args: "none", caughtErrors: "none" }],
			"no-empty": ["error", { allowEmptyCatch: true }],
		},
	},
	{
		files: ["inject.js"],
		languageOptions: {
			globals: { __FY: "off", __trusted: "off", __byPerson: "off" },
		},
		rules: {
			"no-unused-vars": ["error", { varsIgnorePattern: "^__(FY|byPerson)$", args: "none", caughtErrors: "none" }],
		},
	},
	{
		files: ["compat/*.js", "decky_runtime/**/*.js", "examples/decky-style/main.js"],
		languageOptions: { globals: { module: "readonly" } },
	},
	{
		files: ["decky_runtime/compat/decky-host.js"],
		languageOptions: {
			globals: {
				createFrameyDeckyBridge: "readonly",
				createFrameyDeckyControls: "readonly",
				createFrameyDeckyDialogs: "readonly",
				createFrameyDeckyFields: "readonly",
				createFrameyDeckyFiles: "readonly",
				createFrameyDeckyFrame: "readonly",
				createFrameyDeckyWorld: "readonly",
				createFrameyDeckyIcon: "readonly",
				createFrameyDeckyLooks: "readonly",
				createFrameyDeckyNames: "readonly",
				createFrameyDeckyButtons: "readonly",
				createFrameyDeckyReorder: "readonly",
				createFrameyDeckyRoutes: "readonly",
				createFrameyDeckyStreams: "readonly",
				createFrameyDeckyTabs: "readonly",
				createFrameyDeckyToasts: "readonly",
				frameyDeckySteamWords: "readonly",
			},
		},
	},
	{
		files: ["decky_runtime/steam/*.js", "inside_steam/*.js"],
		languageOptions: {
			globals: {
				createFrameyGuards: "readonly",
				createFrameyLayout: "readonly",
				createFrameyPartViews: "readonly",
				createFrameyRoom: "readonly",
				createFrameyPageChanges: "readonly",
				createFrameyOwnRoom: "readonly",
				createFrameySteamTabs: "readonly",
				frameyChangePart: "readonly",
				createFrameyOnTop: "readonly",
				createFrameySteamWindows: "readonly",
				createFrameyWindowStyles: "readonly",
				createFrameyWindowScripts: "readonly",
				createFrameyCareful: "readonly",
				createFrameyMistakes: "readonly",
				createFrameyQuietParts: "readonly",
				createFrameyPatchList: "readonly",
				createFrameyRoomApi: "readonly",
				createFrameyRoomPages: "readonly",
				createFrameyKeptPage: "readonly",
				frameyFindParts: "readonly",
				createFrameySteamData: "readonly",
				createFrameyDeckyAssets: "readonly",
				createFrameyDeckyHost: "readonly",
				createFrameyDeckyMenus: "readonly",
				createFrameyDeckyNavigation: "readonly",
				createFrameyDeckyNotice: "readonly",
				createFrameyDeckySidebar: "readonly",
			},
		},
		rules: { "no-redeclare": ["error", { builtinGlobals: false }] },
	},
	{
		files: ["decky_runtime/client.js"],
		languageOptions: {
			globals: {
				createFrameyDeckyAssets: "readonly",
				createFrameyDeckyHost: "readonly",
				createFrameyDeckyMenus: "readonly",
				createFrameyDeckyModules: "readonly",
				createFrameyDeckyNavigation: "readonly",
				createFrameyDeckyNotice: "readonly",
				createFrameyDeckyPlace: "readonly",
				createFrameyDeckySidebar: "readonly",
				createFrameyDeckyStore: "readonly",
				createFrameyViewRuntime: "readonly",
				FRAMEY_DECKY_ROOMS: "readonly",
			},
		},
	},
	{
		files: ["decky_runtime/frontend/known.js"],
		/* The importer's lists, put before this file. */
		languageOptions: {
			globals: { FRAMEY_DECKY_HELD: "readonly", FRAMEY_DECKY_NOTES: "readonly", FRAMEY_DECKY_RIGHTS: "readonly" },
		},
		rules: {
			"no-unused-vars": [
				"error",
				{
					varsIgnorePattern: "^(FRAMEY_DECKY_(HARMLESS|ASKABLE)|frameyDecky(Expected|Note))$",
					args: "none",
					caughtErrors: "none",
				},
			],
		},
	},
	{
		files: ["decky_runtime/frontend/{report,check,expect,import,store}.js"],
		languageOptions: {
			/* One bundle, in this order: known, report, check, expect, import, store. */
			globals: {
				FRAMEY_DECKY_BUILT: "readonly",
				FRAMEY_DECKY_HARMLESS: "readonly",
				FRAMEY_DECKY_ASKABLE: "readonly",
				FRAMEY_DECKY_STEPS: "readonly",
				frameyDeckyExpected: "readonly",
				frameyDeckyNote: "readonly",
				frameyDeckyRight: "readonly",
				createFrameyDeckyReport: "writable",
				createFrameyDeckyCheck: "writable",
				createFrameyDeckyExpect: "writable",
				createFrameyDeckyImport: "writable",
			},
		},
		rules: {
			"no-redeclare": ["error", { builtinGlobals: false }],
			"no-unused-vars": [
				"error",
				{
					varsIgnorePattern: "^createFrameyDecky(Report|Check|Expect|Import|Store)$",
					args: "none",
					caughtErrors: "none",
				},
			],
		},
	},
	{
		files: ["examples/decky-style/source.js"],
		languageOptions: { globals: { createDeckySourceAdapter: "readonly" } },
	},
];
