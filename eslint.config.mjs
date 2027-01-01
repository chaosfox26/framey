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
		files: [
			"compat/*.js",
			"decky_runtime/**/*.js",
			"examples/decky-style/main.js",
			"fy-headset.js",
			"fy-steam-news.js",
		],
		languageOptions: { globals: { module: "readonly" } },
	},
	{
		files: ["fy-download.js", "fy-work.js"], // Framey sends each of them as one with the file it needs.
		languageOptions: { globals: { createFrameyPieces: "readonly", createFrameyRuns: "readonly" } },
	},
	{
		files: ["decky_runtime/compat/framey-view.js"],
		languageOptions: { globals: { createFrameyViewProps: "readonly" } },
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
				createFrameyDeckyOldCalls: "readonly",
				createFrameyDeckyFrame: "readonly",
				createFrameyDeckyWorld: "readonly",
				createFrameyDeckyIcon: "readonly",
				createFrameyDeckyLooks: "readonly",
				createFrameyDeckyNames: "readonly",
				createFrameyDeckyPlaces: "readonly",
				createFrameyDeckyButtons: "readonly",
				createFrameyDeckyReorder: "readonly",
				createFrameyDeckyRoutes: "readonly",
				createFrameyDeckySleep: "readonly",
				createFrameyDeckyStreams: "readonly",
				createFrameyDeckyDoor: "readonly",
				createFrameyDeckyTabs: "readonly",
				createFrameyDeckyToasts: "readonly",
				frameyDeckySteamWords: "readonly",
			},
		},
	},
	{
		files: ["decky_runtime/compat/decky-door.js"],
		languageOptions: { globals: { frameyDeckyAddress: "readonly" } },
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
				createFrameyLeftBehind: "readonly",
				createFrameyOwnWindows: "readonly",
				createFrameyWindowScripts: "readonly",
				createFrameyCareful: "readonly",
				createFrameyMistakes: "readonly",
				createFrameyQuietParts: "readonly",
				createFrameyPatchList: "readonly",
				createFrameyHeadset: "readonly",
				createFrameySteamNews: "readonly",
				createFrameyPieces: "readonly",
				createFrameyRuns: "readonly",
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
				frameyDeckyFile: "readonly",
				createFrameyViewRuntime: "readonly",
				FRAMEY_DECKY_ROOMS: "readonly",
			},
		},
	},
	{
		files: ["decky_runtime/frontend/known.js"],
		/* The importer's lists, put before this file. */
		languageOptions: {
			globals: { FRAMEY_DECKY_HELD: "readonly", FRAMEY_DECKY_NOTES: "readonly", FRAMEY_DECKY_ROOMS: "readonly" },
		},
		rules: {
			"no-unused-vars": [
				"error",
				{
					varsIgnorePattern: "^(FRAMEY_DECKY_(HARMLESS|ASKABLE)|frameyDecky(Expected|Note|Asks|Facts|Built))$",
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
				frameyDeckyAsks: "readonly",
				frameyDeckyBuilt: "readonly",
				frameyDeckyFacts: "readonly",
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
					varsIgnorePattern: "^(createFrameyDecky(Report|Check|Expect|Import|Store)|frameyDeckyFile)$",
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
