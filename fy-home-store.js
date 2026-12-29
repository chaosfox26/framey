/* The Store page: finding a plugin, seeing whether it suits this headset, and adding it.
   Front door: open(page), resume(id) for an install that began before this window was opened, and install(…), which
   fy-home-file.js uses as well. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { BESIDE, PER_PAGE, call, failure, fit, list, node, obj, plain, text } = core.homeKit;
	core.homePages = core.homePages || {};
	/* The later screen that tells how an earlier request ended, so that request does not tell it as well. It is kept here,
	   because Framey may have been closed and opened again since that request. */
	let teller = null;
	core.homePages.store = ui => {
		const {
			about,
			act,
			alive,
			card,
			foot,
			forget,
			iconButton,
			keepFocus,
			landing,
			loading,
			onScreen,
			pager,
			problem,
			reader,
			remember,
			row,
			rows,
			said,
			show,
			tab,
			tabsBar,
			tell,
			top,
			unavailable,
			working,
		} = ui;
		const ask = extra => ({ source: "stable", offset: 0, limit: 100, sort: "name", ...extra });
		let store = null;
		/* With an id, the newest entry of that plugin is shown, with the message on its page. */
		const openStore = (page = 0, message, refresh = false, id = "") => {
			const at = loading("store");
			return call("catalog_list", ask({ refresh })).then(reply => {
				if (!alive(at)) return;
				if (reply.error && !list(reply.rows).length) return unavailable("store", text(String(reply.error)));
				store = {
					rows: list(reply.rows).filter(x => typeof x.id === "string"),
					old: reply.stale === true || reply.origin === "bundled",
					/* Why nothing can be installed from this list, in the service's words, or nothing. */
					hold: obj(reply.hold),
				};
				const place = store.rows.findIndex(x => x.id === id);
				if (id && place < 0) {
					if (message) tell(message);
					return shop(page);
				}
				if (!id && refresh && reply.no_connection === true)
					return shop(page, "No connection. You can look, but not install.", "ask", true);
				if (!id) return shop(page, message);
				details(store.rows[place], place, () => shop(Math.floor(place / PER_PAGE)), message);
			});
		};
		const offer = x => {
			const sure = fit(x, false),
				item = {
					id: x.id,
					name: text(x.name, 80) || x.id,
					maker: text(x.maker, 120),
					sub: text(x.description, 200),
					icon: x.id === "fan" ? "fan" : "",
					version: x.version,
					store: x.picture === true && { source: "stable", id: x.id },
				};
			if (x.installed) return { ...item, tag: x.update_available && x.eligible ? "Update" : "Installed" };
			if (x.eligible !== true && sure.status !== "bad") return { ...item, tag: "Can't add here", tagTone: "ask" };
			return { ...item, tag: sure.short, tagTone: sure.status === "likely" ? "soft" : sure.status };
		};
		/* again keeps Refresh beside the message, in the place of Search, where there is room for it. */
		const shop = (page = 0, message, tone, again = false) => {
			const count = Math.max(1, Math.ceil(store.rows.length / PER_PAGE));
			page = Math.max(0, Math.min(page, count - 1));
			const old = store.old && !message,
				retry = again && page === 0,
				/* Later pages keep room for two arrows. With Refresh and its mark, the other buttons are on the first page only. */
				tight = old && page > 0;
			remember({ tab: "store", ...(page && { page }) });
			/* A message needs the room of the page count, and beside it that of the button, which is back on the next screen. */
			const long = text(message).length > (count > 1 ? 20 : BESIDE),
				file = core.homeFile && core.homeFile(ui),
				addOwn = () => file.start(() => shop(page));
			show([
				tabsBar("store"),
				store.rows.length
					? rows(
							...store.rows
								.slice(page * PER_PAGE, page * PER_PAGE + PER_PAGE)
								.map((x, i) =>
									row(offer(x), page * PER_PAGE + i, () => details(x, page * PER_PAGE + i, () => shop(page))),
								),
						)
					: node("fyh-none", "The Store is empty right now."),
				foot(
					!long && !retry && !tight && act("Search", () => search("")),
					!message &&
						file &&
						!tight &&
						(old ? iconButton("plus", "File or link", addOwn) : act("File or link", addOwn)),
					(old || retry) && act("Refresh", () => openStore(page, "", true)),
					said(message || (old ? "Saved list" : ""), tone),
					/* The buttons need the room of the page count, also where the letters are wider. */
					pager(page, count, to => shop(to), !!message || !!file),
				),
			]);
		};
		/* The full Store page: other lists, categories, sorting and everything a plugin declares. */
		const filters = () => act("More filters", () => framey.open("#discover"));
		const search = word => {
			const back = () => shop();
			const field = document.createElement("input");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.setAttribute("aria-label", "Search the Store");
			field.placeholder = "Search";
			field.maxLength = 80;
			field.value = word;
			const results = node("fyh-rows"),
				more = node("fyh-foot");
			const fill = (page = 0) => {
				const words = field.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
				const hits = store.rows.filter(x => {
					const all = [x.name, x.description, x.id, ...(Array.isArray(x.tags) ? x.tags : [])].join(" ").toLowerCase();
					return words.every(w => all.includes(w));
				});
				const count = Math.ceil(hits.length / PER_PAGE);
				const found = hits.length
					? hits
							.slice(page * PER_PAGE, page * PER_PAGE + PER_PAGE)
							.map((x, i) => row(offer(x), i, () => details(x, i, () => search(field.value))))
					: [node("fyh-none", "Nothing matches. Try a shorter word.")];
				keepFocus(() => {
					results.replaceChildren(...found);
					more.replaceChildren(...[filters(), pager(page, count, fill)].filter(Boolean));
				});
			};
			field.addEventListener("input", () => fill());
			show([top(back, field), results, more], back);
			fill();
			field.focus({ preventScroll: true });
		};
		const details = (x, index, back, message) => {
			const item = offer(x),
				sure = fit(x, false),
				story = text(x.description, 4000);
			const again = () => details(x, index, back);
			const everything = () =>
				act("All details", () => (core.openInStore ? core.openInStore(x.id) : framey.open("#discover")));
			let main;
			const held = x.eligible === true && text(store.hold.message, 300),
				update = () => act("Update Framey", () => tab("settings", "check"), "fyh-go");
			if (held)
				main =
					store.hold.reason === "newer_list" ? update() : act("Refresh first", () => openStore(0, "", true), "fyh-go");
			else if (x.eligible === true)
				main = act(x.installed ? "Update" : "Install", () => review(x, index, again), "fyh-go");
			else if (sure.wantsNewer) main = update();
			else if (x.installed) main = act("Manage", () => ui.pages.plugins.find(x.id), "fyh-go");
			const why = held
				? held
				: !x.installed && x.eligible !== true && sure.status !== "bad"
					? plain(text(x.reason, 300))
					: "";
			show(
				[
					top(back, "Store"),
					about(
						item,
						index,
						[x.version && "Version " + text(x.version, 40), x.installed && "Installed"].filter(Boolean).join(", "),
						"soft",
						message ? node("fyh-text fyh-why", message) : story && node("fyh-text", story),
						/* Why nothing can be installed from this list takes the room of the card, which counts once it can be. */
						!held && text(message, 600).length < 100 && card(sure),
						why && node("fyh-text fyh-ask" + (held ? " fyh-why" : ""), why),
					),
					foot(
						main,
						story.length > 90 ? act("Read more", () => reader(item.name, story, again, everything)) : everything(),
					),
				],
				back,
			);
		};
		const review = (x, index, back) => {
			const item = offer(x);
			show(
				[
					top(back, x.installed ? "Update" : "Install"),
					about(
						item,
						index,
						x.version ? "Version " + text(x.version, 40) : "",
						"soft",
						node("fyh-text", "Plugins can do anything you can do on this headset."),
						node(
							"fyh-text fyh-soft",
							"Only add it if you trust " +
								(text(obj(x.source).repository).replace(/^https:\/\/github\.com\//, "") || "its maker") +
								".",
						),
					),
					foot(
						act(x.installed ? "Update" : "Install", () => install(x, index, back), "fyh-go"),
						act("Cancel", back),
					),
				],
				back,
			);
		};
		/* Says how far an install is, and offers Cancel for as long as that can still work. It asks once; after that the
		   service tells. Older services do neither, and then the plain waiting screen stays as it is. */
		const follow = (id, { at, progress }, first, ended = () => {}) => {
			let cancelling = false,
				tooLate = false,
				over = false,
				now = first;
			const cancel = () => {
				const job = now;
				cancelling = true;
				draw(job);
				call("catalog_cancel", { job: job.job }).then(reply => {
					cancelling = false;
					tooLate = !!reply.error;
					if (reply.error && alive(at)) draw(now);
				});
			};
			const stopIt = act("Cancel", cancel);
			const draw = job => {
				now = job;
				const { done, total } = obj(job.measured),
					share = total > 0 ? Math.min(1, done / total) : 0,
					size =
						total > 0 ? ", " + Math.round(share * 100) + "%" : done > 0 ? ", " + (done / 1e6).toFixed(1) + " MB" : "";
				const stopping = cancelling || job.state === "cancelling",
					can = job.can_cancel === true && !stopping && !tooLate;
				progress(
					stopping ? "Cancelling…" : text(job.label, 80) + size,
					(job.index - 1 + share) / job.total,
					can || stopping
						? "You can close Framey. This will carry on."
						: "Too late to cancel. You can close Framey. This will carry on.",
					stopIt,
					can,
				);
			};
			const hear = job => {
				if (!alive(at)) return stop();
				if (over || !job || job.id !== id) return;
				if (job.state === "running" || job.state === "cancelling") return draw(job);
				over = true;
				stop();
				ended(job);
			};
			let off = null;
			const stop = () => {
				if (off) off();
				off = null;
			};
			const listen = () => {
				if (!alive(at) || !core.listen) return;
				off = core.listen("catalog_progress", hear);
				ui.onLeave(stop);
			};
			/* For when the request was answered and the last message about it has not come, or was lost. */
			const look = () => call("catalog_job").then(reply => hear(reply.job));
			if (first) {
				listen();
				draw(first);
				return look;
			}
			call("catalog_job").then(reply => {
				if (reply.error || !("job" in reply)) return;
				listen();
				hear(reply.job);
			});
			return look;
		};
		const tells = (id, { at }) => (teller = { id, told: false, here: () => alive(at) });
		const listed = x => () =>
			call("catalog_install", { source: "stable", id: x.id, identity: x.identity, confirm: true });
		/* "request" asks the service for the install, so a plugin from a file takes the same way as one from the Store. */
		const install = (x, index, back, request = listed(x)) => {
			const item = offer(x);
			if (teller && teller.told) teller = null;
			const screen = working("Store", item, index, x.installed ? "Updating" : "Installing", () => openStore()),
				{ at } = screen;
			/* Adding a plugin can reload this page, so say where to land. */
			remember({ tab: "plugins", added: x.id });
			const refused = (wrong, code) =>
				problem(
					"Store",
					wrong,
					back,
					code === "stale_catalog"
						? () => openStore(0, "", true)
						: code === "changed"
							? back
							: () => install(x, index, back, request),
					x,
					text(code, 60) || "unconfirmed_install",
				);
			const asked = request();
			follow(x.id, screen);
			return asked.then(reply => {
				const wrong =
					reply.error || reply.ok !== x.id
						? (reply.error && failure(reply)) || "Framey could not confirm it was installed. Check the Plugins page."
						: "";
				if (wrong) forget(x.id);
				if (!alive(at)) {
					if (teller && teller.id === x.id && teller.told) return;
					if (teller && teller.id === x.id && teller.here()) return teller.look();
					/* Opening Framey again leads to the plugin, and that page says it is ready. */
					if (!wrong && !onScreen() && landing(x.id)) return;
					return tell(
						item.name + (wrong ? (x.installed ? " was not updated" : " was not installed") : " is ready"),
						wrong,
					);
				}
				if (reply.code === "cancelled") return openStore(0, "Cancelled. Nothing was changed.");
				/* It is not installed again without being asked. */
				if (reply.code === "removed") return openStore(0, wrong, false, x.id);
				if (reply.code === "busy" || reply.busy === true)
					return waitForFirst(x, item, index).then(waiting => waiting || refused(wrong, reply.code));
				if (wrong) return refused(wrong, reply.code);
				const done = () => {
					const ready = item.name + " is ready";
					/* The service may load the window again before the next page has its answers. */
					remember({ tab: "plugins", arrived: x.id });
					if (ui.pages.plugins) ui.pages.plugins.arrived(x.id, ready);
					else tab("plugins", 0, ready);
				};
				return core.homeNews ? core.homeNews(ui, item.name, done) : done();
			});
		};
		/* An earlier request for the same plugin can still be ending, for example after the plugin was removed. Shows how
		   far that is, and offers Install once it has ended. Says false when something else keeps Framey busy. */
		const waitForFirst = (x, item, index) =>
			call("catalog_job").then(reply => {
				const job = obj(reply.job);
				if (job.id !== x.id || (job.state !== "running" && job.state !== "cancelling")) return false;
				const screen = working("Store", item, index, "Finishing the last request", () => openStore());
				const mine = tells(x.id, screen);
				mine.look = follow(x.id, screen, job, last => {
					mine.told = true;
					if (last.state === "ok") return ui.pages.plugins.added(x.id);
					openStore(0, text(last.error, 600) || "The last request has ended.", false, x.id);
				});
				return true;
			});
		const resume = (id, at) =>
			call("catalog_job").then(reply => {
				const job = obj(reply.job);
				if (job.id !== id || !alive(at)) return;
				const back = () => openStore(),
					over = last => {
						forget(id);
						if (last.state === "ok") return ui.pages.plugins.added(id);
						if (last.state === "failed")
							problem(
								"Store",
								text(last.error, 600) || "The plugin was not added.",
								back,
								null,
								null,
								"unconfirmed_install",
							);
					};
				if (job.state !== "running" && job.state !== "cancelling") return over(job);
				const screen = working("Store", { id, name: id }, 0, "Installing", back),
					mine = tells(id, screen);
				mine.look = follow(id, screen, job, last => {
					mine.told = true;
					over(last);
				});
			});

		return { open: openStore, resume, install };
	};
})();
