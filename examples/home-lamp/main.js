/* One lamp, one button. This page never learns where the lamp is: Framey asks the person and passes the requests on. */
Framey.register({
	/* Framey draws this page again after its question, so asking for the state here is all it takes. */
	async render(box, api) {
		const words = Framey.el("font-size:20px;margin-top:12px", "");

		/* "/toggle" is made up. The maker of your lamp says which path and method it understands. */
		const toggle = async () => {
			let text = "Done";
			try {
				const { status } = await api.fetch("home://lamp/toggle", { method: "POST" });
				if (status < 200 || status > 299) text = "The lamp answered with " + status;
			} catch (error) {
				text = error.message;
			}
			show(await api.home.state("lamp"), text);
		};
		const choose = () => api.home.choose("lamp").catch(error => (words.textContent = error.message));

		const turn = api.ui.button({ label: "Turn it on or off", primary: true, onclick: toggle });
		const pick = api.ui.button({ label: "Choose a lamp", css: "margin-top:12px", onclick: choose });

		/* The state is how the last request ended. Only a new one finds out whether the lamp is back, so its button stays. */
		const show = (state, text) => {
			turn.style.display = state === "not_allowed" ? "none" : "";
			pick.style.display = state === "ready" ? "none" : "";
			words.textContent = text;
		};

		const state = await api.home.state("lamp");
		show(state, state === "ready" || state === "not_allowed" ? "" : "Your lamp may not be in reach");
		box.append(turn, pick, words);
	},
});
