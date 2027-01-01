/* Works inside Steam's own page. The person is asked before it runs for the first time. */
Framey.register({
	start(steam, api) {
		let looked = 0; // Since the plugin was turned on.

		/* On the page of every game, below the button to play. */
		steam.game((box, game) => {
			looked++;
			box.textContent = "Inside Steam says hello to " + game.name;
		});

		/* On Steam's home page, below its row of games. */
		steam.home(box => {
			box.textContent = "Inside Steam is on your home page";
		});

		/* A tab in Steam's library. */
		steam.library({
			id: "main",
			title: "Inside Steam",
			draw(box) {
				box.textContent = "A tab of a plugin in your library";
			},
		});

		/* A tab in the side menu. */
		steam.tab({
			id: "main",
			title: "Inside Steam",
			icon: "IS",
			draw(box) {
				const page = box.ownerDocument,
					text = page.createElement("p"),
					button = page.createElement("button");
				text.textContent = "Pages of games opened: " + looked;
				button.textContent = "Say hello";
				button.style.minHeight = "48px";
				button.onclick = async () => {
					try {
						await api.steam.notify({ title: "Hello", body: "From inside Steam" });
					} catch (error) {
						text.textContent = error.message; // For example when messages are turned off.
					}
				};
				box.append(text, button);
			},
		});
	},
});
