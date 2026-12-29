/* Decky's openFilePicker, shown by Framey's own picker. The plugin's helper lists the folders
 * (decky_files.py); `ask` puts a question to it. */
const createFrameyDeckyFiles = function ({ api, name, ask }) {
	const FOLDER = 1,
		LISTED_TYPES = 16; // As many as fy_files.py takes.
	const answered = async question => {
		const reply = await ask(question);
		if (!reply || typeof reply !== "object" || reply.error)
			throw new Error(String(reply?.error || "This plugin's helper cannot open your files"));
		return reply;
	};
	/* What the plugin itself wants to see: file types, and its own pattern or function. */
	const wanted = (types, filter) => {
		const ends = types.map(type => "." + type.replace(/^\./, "").toLowerCase());
		return entry => {
			if (entry.type === "dir") return true;
			if (ends.length && !ends.some(end => entry.name.toLowerCase().endsWith(end))) return false;
			try {
				if (typeof filter?.exec === "function") return entry.name.search(filter) !== -1;
				if (typeof filter === "function")
					return !!filter({ name: entry.name, isdir: false, ishidden: entry.name.startsWith("."), size: entry.size });
			} catch {} // A broken filter hides nothing.
			return true;
		};
	};
	async function choose(folder, startPath, { filter, types, hidden }) {
		const open = folder ? api.pickFolder : api.pickFile;
		if (typeof open !== "function") throw new Error("Framey cannot open its file picker here");
		types = (Array.isArray(types) ? types : []).filter(type => typeof type === "string" && type);
		const exts = !folder && types.length && types.length <= LISTED_TYPES ? types : undefined;
		const start = await answered({ start: typeof startPath === "string" ? startPath : "" });
		const keep = wanted(types, filter);
		let listed = false;
		const chosen = await open({
			title: name + (folder ? ": choose a folder" : ": choose a file"),
			root: start.root,
			path: start.path,
			async list({ root, path }) {
				listed = true;
				const question = { root: root ?? null, path, dirs_only: folder, hidden: hidden === true, exts };
				const reply = await ask({ list: question });
				return Array.isArray(reply?.entries) ? { ...reply, entries: reply.entries.filter(keep) } : reply;
			},
		});
		if (!listed)
			throw new Error(
				chosen ? "Choosing a file for this plugin needs a newer Framey" : "Framey's file picker is already open",
			);
		if (!chosen) throw new Error("User canceled");
		return answered({ chosen: { root: chosen.root, path: chosen.path } });
	}
	return Object.freeze({
		openFilePicker: (select, startPath, includeFiles, _includeFolders, filter, types, hidden) =>
			choose(select === FOLDER || includeFiles === false, startPath, { filter, types, hidden }),
		/* Before Decky's present form: the path first, and files unless told otherwise. */
		legacyFilePicker: (startPath, includeFiles, filter, options) =>
			choose(includeFiles === false, startPath, { filter, types: options?.validFileExtensions }),
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyFiles };
