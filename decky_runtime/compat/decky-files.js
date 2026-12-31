/* Decky's openFilePicker, answered by the page on which Framey lets a person choose a file or folder (api.files.choose).
 * Decky gives whole paths back, and the plugin's own helper opens them. */
const createFrameyDeckyFiles = function ({ api }) {
	const FOLDER = 1;
	const words = value => (typeof value === "string" ? value : "");
	/* A plugin's own function cannot leave its page, so it is asked about what the person took, in Decky's words. */
	const suits = (filter, { path, realpath, size, modified, created }) => {
		if (typeof filter !== "function") return true;
		const name = path.slice(path.lastIndexOf("/") + 1);
		try {
			return !!filter({ name, isdir: false, ishidden: name.startsWith("."), realpath, size, modified, created });
		} catch {
			return true; // A broken filter hides nothing.
		}
	};
	async function choose(folder, start, { filter, types, hidden, every }) {
		if (!api.files?.choose) throw new Error("Choosing a file for this plugin needs a newer Framey");
		const pattern = typeof filter?.exec === "function" ? [filter.source, filter.flags] : undefined;
		const wanted = (Array.isArray(types) ? types : []).filter(words);
		const what = {
			folder,
			start: words(start),
			types: wanted.includes("all_files") ? [] : wanted, // Decky's word for every file.
			hidden: hidden === true,
			only: every === false,
			pattern,
			again: false,
		};
		for (;;) {
			const [taken] = (await api.files.choose({ ...what })) || [];
			if (!taken) throw new Error("User canceled");
			if (folder || suits(filter, taken)) return { path: taken.path, realpath: taken.realpath };
			what.start = taken.path.slice(0, taken.path.lastIndexOf("/")) || "/";
			what.again = true;
		}
	}
	return Object.freeze({
		openFilePicker: (select, start, includeFiles, _includeFolders, filter, types, hidden, every) =>
			choose(select === FOLDER || includeFiles === false, start, { filter, types, hidden, every }),
		/* Before Decky's present form: the path first, and files unless told otherwise. */
		legacyFilePicker: (start, includeFiles, filter, options) =>
			choose(includeFiles === false, start, { filter, types: options?.validFileExtensions }),
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyFiles };
