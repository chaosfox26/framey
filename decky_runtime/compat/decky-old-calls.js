/* serverAPI.callServerMethod asked Decky's own server for something, by a name. Framey has no such server, but it has
 * nearly all of what was asked for. So the plugin gets Decky's answer for a call that failed, and its maker reads what to
 * use instead. None of the 121 plugins in Decky's store calls it (counted on 31 December 2026). */
const createFrameyDeckyOldCalls = function ({ missing, warn = () => {} }) {
	const PYTHON = " in the plugin's Python, called with serverAPI.callPluginMethod";
	const INSTEAD = {
		http_request: "serverAPI.fetchNoCors",
		execute_in_tab: "serverAPI.executeInTab",
		get_tab_id: "serverAPI.executeInTab, which takes the window's name",
		inject_css_into_tab: "serverAPI.injectCssIntoTab",
		remove_css_from_tab: "serverAPI.removeCssFromTab",
		filepicker_ls: "serverAPI.openFilePicker",
		get_setting: "SettingsManager" + PYTHON,
		set_setting: "SettingsManager" + PYTHON,
		get_user_info: "decky.DECKY_USER and decky.DECKY_USER_HOME" + PYTHON,
	};
	return Object.freeze({
		async callServerMethod(name) {
			const known = Object.hasOwn(INSTEAD, name) ? INSTEAD[name] : "a function" + PYTHON;
			const words = 'callServerMethod("' + String(name).slice(0, 60) + '") is not there in Framey. Use ' + known + ".";
			missing("serverAPI.callServerMethod");
			warn(words);
			return { success: false, result: words };
		},
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyOldCalls };
