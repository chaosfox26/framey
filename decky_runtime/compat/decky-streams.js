/* The address of something that a plugin's page needs before it opens, or "" when there is none in time. */
const frameyDeckyAddress = async function ({ ask, clock, say }) {
	const ADDRESS = /^http:\/\/127\.0\.0\.1:[1-9]\d{0,4}\/[a-f0-9]{64}$/,
		TELL_AFTER = 1000,
		WAIT = 10000; // As long as Framey gives a helper to start.
	let slow, late;
	const answer = Promise.resolve(ask()).then(
		reply => (ADDRESS.test(reply?.address) ? reply.address : ""),
		() => "", // The plugin's first own call says why its helper does not start.
	);
	const told = new Promise(resolve => {
		slow = clock.setTimeout(() => say("starting"), TELL_AFTER);
		late = clock.setTimeout(resolve, WAIT, "");
	});
	const address = await Promise.race([answer, told]);
	clock.clearTimeout(slow);
	clock.clearTimeout(late);
	say("ready");
	return address;
};
/* A plugin's own files, and Decky's getExternalResourceURL. Framey serves both (own_files.py), or the plugin's helper where
 * that part is missing. Here the page learns the address before it opens, because the plugin's text and the page's rules
 * need it. Without an address the plugin opens as it would have anyway. */
const createFrameyDeckyStreams = function ({ ask, clock, say }) {
	const DECKY = "http://127.0.0.1:1337/plugins/";
	let address = "";
	return Object.freeze({
		/* What the page may load pictures, sound, films and fonts from, or "". */
		async open() {
			address = await frameyDeckyAddress({ ask, clock, say });
			return address && address + "/";
		},
		/* The build tools of Decky plugins write these addresses out in full, also for styles. */
		source: text => (address ? text.replaceAll(DECKY, address + "/plugins/") : text),
		mine: url => address !== "" && url.startsWith(address + "/"),
		external: url => address && address + "/web?url=" + encodeURIComponent(String(url)),
	});
};
if (typeof module === "object" && module && module.exports)
	module.exports = { createFrameyDeckyStreams, frameyDeckyAddress };
