/* For makers: holds React's own tools in Steam's page. fy_react_tools.py puts this in front of the tool, for one loading of
   the page, and hands the tool over as `run`. Framey makes the tool's only connection, so it can end it: the tool then
   stays silent, because it was given that one and looks for no other. */
run => {
	if (window.top !== window || location.origin !== "@PAGE_ORIGIN@" || window.FrameyReactTools) return;
	let socket = null,
		tool;
	window.FrameyReactTools = Object.freeze({
		on: () => !!socket && socket.readyState < 2,
		end: () => {
			if (socket) socket.close();
			return false;
		},
	});
	const held = theirs => ({
		initialize: (...choices) => theirs.initialize(...choices),
		connectToDevTools: options => {
			socket = new WebSocket("ws://127.0.0.1:8097");
			return theirs.connectToDevTools({ ...options, websocket: socket });
		},
	});
	Object.defineProperty(window, "ReactDevToolsBackend", {
		configurable: true,
		get: () => tool,
		set: theirs => {
			tool = held(theirs);
		},
	});
	try {
		run();
	} catch (error) {
		console.error("Framey: React's tools did not start.", String(error));
	}
	delete window.ReactDevToolsBackend;
};
