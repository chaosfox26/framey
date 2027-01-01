/* The Store page: finding a plugin, seeing whether it suits this headset, and adding it.
   Front door: open(page), resume(id) for an install that began before this window was opened, install(…), which
   fy-home-file.js uses as well, and back(from, message) for when a removal that began in a Store is over. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { PER_PAGE, add, brief, call, failure, fit, list, node, obj, plain, text } = core.homeKit;
	const T = core.word;
	core.homePages = core.homePages || {};
	/* The later screen that tells how an earlier request ended, so that request does not tell it as well. It is kept here,
	   because Framey may have been closed and opened again since that request. */
	let teller = null;
	core.homePages.store = ui => {
		/* Without fy-store-data.js there are no words about its upkeep, and the rest of the page works. */
		const { facts = {}, orders } = core.storeData || {};
		const {
			about,
			act,
			alive,
			button,
			card,
			foot,
			iconButton,
			forget,
			keepFocus,
			landing,
			loading,
			makeRoom,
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
			wait,
			working,
		} = ui;
		const rights = core.homeRights && core.homeRights(ui);
		/* The larger Store and this page follow the same choice. */
		const kept = () => (orders ? orders.kept("framey") : "");
		const sorted = value => (orders ? orders.asks(value) : { sort: "name" });
		const ask = (extra, order = kept()) => ({ source: "stable", offset: 0, limit: 100, ...sorted(order), ...extra });
		let store = null;
		/* The first page keeps its last row for Decky's list, so it holds one plugin less. Ours always stand first. */
		const FIRST = PER_PAGE - 1,
			startOf = page => (page ? FIRST + (page - 1) * PER_PAGE : 0),
			pageWith = place => (place < FIRST ? 0 : 1 + Math.floor((place - FIRST) / PER_PAGE)),
			decky = () =>
				framey.pages.decky_store &&
				row({ name: T("decks.name"), sub: T("decks.sub"), icon: "layers" }, FIRST, () => framey.open("#decky-store"));
		/* With an id, the newest entry of that plugin is shown, with the message on its page. */
		const openStore = (page = 0, message, refresh = false, id = "", typed = "") => {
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
				if (!id && refresh && reply.no_connection === true) return shop(page, T("ht.no_connection"), "ask", true);
				if (!id) return shop(page, message);
				const words = text(typed, 80);
				details(store.rows[place], place, words ? searched(words) : () => shop(pageWith(place)), message);
			});
		};
		/* A card in a list that stands by day says that day, in the place of its maker. */
		const inList = (x, order) => {
			const item = offer(x);
			const why = orders && orders.why(order, x);
			return why ? { ...item, above: [why, item.above].filter(Boolean).join(" · "), maker: "" } : item;
		};
		const offer = x => {
			const sure = fit(x, false),
				item = {
					id: x.id,
					name: text(x.name, 80) || x.id,
					maker: text(x.maker, 120),
					above: facts.closed && facts.closed(x),
					sub: text(x.description, 200),
					icon: x.id === "fan" ? "fan" : "",
					version: x.version,
					store: x.picture === true && { source: "stable", id: x.id },
				};
			if (x.installed) return { ...item, tag: x.update_available && x.eligible ? T("ht.update") : T("ht.installed") };
			if (x.eligible !== true && sure.status !== "bad") return { ...item, tag: T("ht.cant_add_here"), tagTone: "ask" };
			return { ...item, tag: sure.short, tagTone: sure.status === "likely" ? "soft" : sure.status };
		};
		/* again keeps Refresh beside the message, in the place of Search, where there is room for it. */
		const shop = (page = 0, message, tone, again = false) => {
			const count = store.rows.length ? pageWith(store.rows.length - 1) + 1 : 1;
			page = Math.max(0, Math.min(page, count - 1));
			const old = store.old && !message,
				retry = again && page === 0,
				/* Later pages keep room for two arrows. With Refresh and its mark, the other buttons are on the first page only. */
				tight = old && page > 0;
			remember({ tab: "store", ...(page && { page }) });
			const note = said(message || (old ? T("ht.saved_list") : ""), tone),
				find = !retry && !tight && act(T("ht.search"), () => search(""));
			const file = core.homeFile && core.homeFile(ui),
				addOwn = () => file.start(() => shop(page));
			show([
				tabsBar("store"),
				!store.rows.length && node("fyh-none", T("ht.the_store_is_empty_right_now")),
				rows(
					...store.rows
						.slice(startOf(page), startOf(page + 1))
						.map((x, i) =>
							row(inList(x, kept()), startOf(page) + i, () => details(x, startOf(page) + i, () => shop(page))),
						),
					page === 0 && decky(),
				),
				foot(
					find,
					!message &&
						file &&
						!tight &&
						(old ? iconButton("plus", T("ht.file_or_link"), addOwn) : act(T("ht.file_or_link"), addOwn)),
					(old || retry) && act(T("ht.refresh"), () => openStore(page, "", true)),
					note,
					/* The buttons need the room of the page count, also where the letters are wider. */
					pager(page, count, to => shop(to), !!message || !!file),
				),
			]);
			/* A message needs the room of the page count, and may need that of the button, which is back on the next screen. */
			if (message) makeRoom(note, find);
		};
		/* The full Store page: other lists, categories, sorting and everything a plugin declares. */
		const filters = () => act(T("ht.more_filters"), () => framey.open("#discover"));
		const names = x => [x.name, x.id, ...(Array.isArray(x.tags) ? x.tags : [])];
		/* The rows for these words, best first. Until fy-search.js is here, or if it is damaged, only letter for letter. */
		const seek = typed => {
			if (core.seek && !store.find) store.find = core.seek(store.rows, x => [names(x), x.description, x.maker]);
			if (store.find) return store.find(typed);
			const words = typed.trim().toLowerCase().split(/\s+/).filter(Boolean);
			const has = x => [...names(x), x.description, x.maker].join(" ").toLowerCase();
			return { rows: store.rows.filter(x => words.every(w => has(x).includes(w))), close: false };
		};
		/* The way back to these finds. It carries the words, so that a removal can come back to them too. */
		const searched = (typed, order) => Object.assign(() => search(typed, order), { typed });
		/* Every order on one page, one press each. While something is searched, the best match stands first, and another
		   order holds until nothing is searched any more. Otherwise the choice is the list's own, and is remembered. */
		const sorting = (typed, now, message) => {
			const back = searched(typed, now),
				searching = !!typed.trim(),
				chosen = searching ? now : kept() || "name";
			const use = value => {
				if (value === chosen || !value) return search(typed, value);
				wait(
					call("catalog_list", ask({}, value)),
					reply => {
						const rows = list(reply.rows);
						if (searching) store.places = new Map(rows.map((x, at) => [x.id, at]));
						else {
							orders.keep("framey", value);
							Object.assign(store, { rows: rows.filter(x => typeof x.id === "string"), find: null });
						}
						search(typed, searching ? value : "");
					},
					wrong => sorting(typed, now, wrong),
					T("ht.not_sorted"),
				);
			};
			const choices = orders.choices({ usual: searching && T("ht.best_match") });
			const grid = add(
				node("fyh-options"),
				...choices.map(([value, name]) => {
					const e = button("fyh-half", name, () => use(value), node("", name));
					e.setAttribute("aria-pressed", String(value === chosen));
					if (value === chosen) e.append(add(node("fyh-good"), core.tools.icon("good", 2.8)));
					if (!value) e.style.gridColumn = "1/-1";
					return e;
				}),
			);
			grid.style.flex = "none";
			show([top(back, T("ht.sort")), grid, foot(said(message, "bad"))], back);
		};
		const search = (word, order = "") => {
			const back = () => shop();
			const field = document.createElement("input");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.setAttribute("aria-label", T("ht.search_the_store"));
			field.placeholder = T("ht.search");
			field.maxLength = 80;
			field.value = word;
			const results = node("fyh-rows"),
				more = node("fyh-foot");
			const fill = (page = 0) => {
				const words = field.value.trim().toLowerCase();
				if (!words) order = "";
				const { rows: found, close } = seek(field.value),
					/* One that is called so stands before one that only speaks of it. */
					place = x => (order ? (store.places.get(x.id) ?? 1e9) : !x.name?.toLowerCase().includes(words)),
					hits = words ? [...found].sort((a, b) => place(a) - place(b)) : found,
					/* The line above the finds takes the room of one. */
					size = close ? PER_PAGE - 1 : PER_PAGE,
					count = Math.ceil(hits.length / size),
					maybe = close && node("fyh-text fyh-soft", T("w.did_you_mean"));
				if (maybe) {
					maybe.setAttribute("role", "status");
					/* In line with the tiles below it. */
					maybe.style.margin = "14px 14px 10px";
				}
				const shown = hits.length
					? hits
							.slice(page * size, page * size + size)
							.map((x, i) =>
								row(inList(x, words ? order : kept()), i, () => details(x, i, searched(field.value, order))),
							)
					: [node("fyh-none", T("ht.nothing_matches"))];
				keepFocus(() => {
					results.replaceChildren(...[maybe, ...shown].filter(Boolean));
					if (sort) sort.hidden = store.rows.length < 2;
					const under = quiet => more.replaceChildren(...[filters(), pager(page, count, fill, quiet)].filter(Boolean));
					under();
					/* In a language with longer words the arrow needs the room of the page count. */
					if (more.scrollWidth > more.clientWidth) under(true);
				});
			};
			field.addEventListener("input", () => fill());
			const sort = orders && iconButton("sort", T("ht.sort"), () => sorting(field.value, order));
			show([top(back, field, sort), results, more], back);
			fill();
			field.focus({ preventScroll: true });
			/* Fetched once, and read in before the first letter comes. */
			if (!core.seek)
				call("asset", { name: "search" }).then(() => {
					if (!core.seek || !field.isConnected) return;
					if (field.value.trim()) fill();
					else seek("");
				});
		};
		const details = (x, index, back, message) => {
			const item = offer(x),
				sure = fit(x, false),
				story = text(x.description, 4000);
			const again = () => details(x, index, back);
			const everything = () =>
				act(T("ht.all_details"), () => (core.openInStore ? core.openInStore(x.id) : framey.open("#discover")));
			let main;
			const held = x.eligible === true && text(store.hold.message, 300),
				/* One press installs it, so what that yes means stands above the button. Whose it is stands under the name. */
				adds = x.eligible === true && !x.installed && !held,
				mark = (adds || x.update_available === true) && rights && rights.mark(x),
				update = () => act(T("ht.update_framey"), () => tab("settings", "check"), "fyh-go");
			if (held)
				main =
					store.hold.reason === "newer_list"
						? update()
						: act(T("ht.refresh_first"), () => openStore(0, "", true), "fyh-go");
			else if (x.eligible === true)
				main = act(x.installed ? T("ht.update") : T("ht.install"), () => install(x, index, again), "fyh-go fyh-slow");
			else if (sure.wantsNewer) main = update();
			else if (x.installed) main = act(T("ht.manage"), () => ui.pages.plugins.find(x.id), "fyh-go");
			const from = { page: pageWith(index), entry: x.id, typed: back.typed },
				remove =
					x.installed && ui.pages.plugins && act(T("hp.remove"), () => ui.pages.plugins.takeOff(x.id, from, again));
			/* On the left, where "Keep it" comes next. The keys still begin at the main button. */
			if (remove) remove.style.order = "-1";
			const why = held
					? held
					: !x.installed && x.eligible !== true && sure.status !== "bad"
						? plain(text(x.reason, 300))
						: "",
				says = story && node("fyh-text", story),
				trust = adds && node("fyh-text", T("press.trust")),
				/* Not a word of blame: what it may mean that nobody looks after it stands below the whole description. */
				whole = [story, facts.closedMeans && facts.closedMeans(x)].filter(Boolean).join("\n\n");
			show(
				[
					top(
						back,
						T("h.store"),
						x.version &&
							ui.pages.plugins &&
							iconButton("layers", T("vs.versions"), () => ui.pages.plugins.versions(x, again, { source: "stable" })),
					),
					about(
						item,
						index,
						[
							x.version
								? T(x.installed ? "ht.version_installed" : "ht.version", { v: text(x.version, 40) })
								: x.installed && T("ht.installed"),
							x.supported === true && T("rights.supported"),
							(facts.looked && facts.looked(x)) || (facts.changed && facts.changed(x)),
							facts.closed && facts.closed(x),
						]
							.filter(Boolean)
							.join(" · "),
						"soft",
						message ? node("fyh-text fyh-why", message) : says,
						mark,
						/* Why nothing can be installed from this list takes the room of the card, which counts once it can be. */
						!held && !mark && text(message, 600).length < 100 && card(adds ? brief(sure) : sure),
						trust,
						why && node("fyh-text fyh-ask" + (held ? " fyh-why" : ""), why),
					),
					foot(
						main,
						remove,
						story.length > 90
							? act(T("ht.read_more"), () => reader(item.name, whole, again, everything))
							: everything(),
					),
				],
				back,
			);
			/* What stands under the name is read whole, and so are the orange words. They say what it does, so the
			   description gives them its room. */
			const page = document.querySelector(".fyh-about"),
				full = () => page.scrollHeight > page.clientHeight;
			page.querySelector(".fyh-sub")?.style.setProperty("-webkit-line-clamp", "3");
			if (says && full()) {
				says.style.webkitLineClamp = 1;
				if (full()) says.remove();
			}
			/* Then everything stands closer together, the card too, and at last a long name keeps to one line. */
			for (const how of ["fyh-close", "fyh-closer", "fyh-closest"]) if (full()) page.classList.add(how);
			/* The sentence about trust gives way first when the room runs out, so it says itself that it does not fit. */
			if (trust && (full() || trust.scrollHeight > trust.clientHeight + 1)) trust.textContent = T("press.trust_short");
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
			const stopIt = act(T("c.cancel"), cancel);
			const draw = job => {
				now = job;
				const { done, total } = obj(job.measured),
					share = total > 0 ? Math.min(1, done / total) : 0,
					size =
						total > 0 ? ", " + Math.round(share * 100) + "%" : done > 0 ? ", " + (done / 1e6).toFixed(1) + " MB" : "";
				const stopping = cancelling || job.state === "cancelling",
					can = job.can_cancel === true && !stopping && !tooLate;
				progress(
					stopping ? T("ht.cancelling") : core.say(text(job.label, 80)) + size,
					(job.index - 1 + share) / job.total,
					can || stopping ? T("h.you_can_close_framey") : T("ht.too_late_to_cancel"),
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
		const install = (x, index, back, request = listed(x), answered = () => false) => {
			const item = offer(x);
			if (teller && teller.told) teller = null;
			const screen = working(T("h.store"), item, index, x.installed ? T("ht.updating") : T("ht.installing"), () =>
					openStore(),
				),
				{ at } = screen;
			/* Adding a plugin can reload this page, so say where to land. */
			remember({ tab: "plugins", added: x.id });
			const refused = (wrong, code) =>
				problem(
					T("h.store"),
					wrong,
					back,
					code === "stale_catalog"
						? () => openStore(0, "", true)
						: code === "changed"
							? back
							: () => install(x, index, back, request, answered),
					x,
					text(code, 60) || "unconfirmed_install",
				);
			const asked = request();
			follow(x.id, screen);
			return asked.then(reply => {
				const wrong =
					reply.error || reply.ok !== x.id
						? (reply.error && failure(reply)) || T("ht.framey_could_not_confirm_it_was_installed")
						: "";
				if (wrong) forget(x.id);
				if (!alive(at)) {
					if (teller && teller.id === x.id && teller.told) return;
					if (teller && teller.id === x.id && teller.here()) return teller.look();
					/* Opening Framey again leads to the plugin, and that page says it is ready. */
					if (!wrong && !onScreen() && landing(x.id)) return;
					return tell(
						T(wrong ? (x.installed ? "ht.was_not_updated" : "ht.was_not_installed") : "ht.is_ready", {
							name: item.name,
						}),
						wrong,
					);
				}
				if (answered(reply)) return;
				if (reply.code === "cancelled") return openStore(0, T("ht.cancelled"));
				/* It is not installed again without being asked. */
				if (reply.code === "removed") return openStore(0, wrong, false, x.id);
				if (reply.code === "busy" || reply.busy === true)
					return waitForFirst(x, item, index).then(waiting => waiting || refused(wrong, reply.code));
				if (wrong) return refused(wrong, reply.code);
				const ready = T("ht.is_ready", { name: item.name });
				/* The service may load the window again before the next page has its answers. */
				remember({ tab: "plugins", arrived: x.id });
				if (ui.pages.plugins) ui.pages.plugins.arrived(x.id, ready);
				else tab("plugins", 0, ready);
			});
		};
		/* An earlier request for the same plugin can still be ending, for example after the plugin was removed. Shows how
		   far that is, and offers Install once it has ended. Says false when something else keeps Framey busy. */
		const waitForFirst = (x, item, index) =>
			call("catalog_job").then(reply => {
				const job = obj(reply.job);
				if (job.id !== x.id || (job.state !== "running" && job.state !== "cancelling")) return false;
				const screen = working(T("h.store"), item, index, T("ht.finishing_the_last_request"), () => openStore());
				const mine = tells(x.id, screen);
				mine.look = follow(x.id, screen, job, last => {
					mine.told = true;
					if (last.state === "ok") return ui.pages.plugins.added(x.id);
					openStore(0, text(last.error, 600) || T("ht.the_last_request_has_ended"), false, x.id);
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
								T("h.store"),
								text(last.error, 600) || T("ht.the_plugin_was_not_added"),
								back,
								null,
								null,
								"unconfirmed_install",
							);
					};
				if (job.state !== "running" && job.state !== "cancelling") return over(job);
				const screen = working(T("h.store"), { id, name: id }, 0, T("ht.installing"), back),
					mine = tells(id, screen);
				mine.look = follow(id, screen, job, last => {
					mine.told = true;
					over(last);
				});
			});

		/* The service loads the window again after a removal, so the next one has to find this place as well. */
		const back = (from, message) => {
			if (from.large && core.storeView) {
				if (message) tell(message);
				return core.storeView.removal.back();
			}
			const { page = 0, entry, typed } = from;
			remember({ tab: "store", page, entry, typed });
			return openStore(page, message, false, entry, typed);
		};

		return { open: openStore, resume, install, back };
	};
})();
