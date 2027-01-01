/* Pop-up dialogs a plugin opens: showModal, ModalRoot and ConfirmModal. Each has its
 * own root and close promise, and none use Steam's modal manager or pop-out windows. */
const createFrameyDeckyDialogs = function ({
	name,
	realm,
	page,
	view,
	active,
	isDisposed,
	missing,
	unsupported,
	safely,
	recordError,
	publish,
	failRuntime,
	closeMenus,
	routes,
}) {
	const dialogs = [];
	let dialogContext = null,
		dialogSequence = 0,
		dialogBaseTitle = "",
		closingAll = false;
	function refreshDialog(record) {
		if (record.closed) return;
		const p = record.config || {},
			dialog = record.dialog;
		const busy = record.actionPending || record.closePending;
		dialog.setAttribute("role", p.bAlertDialog ? "alertdialog" : "dialog");
		record.close.hidden = !!p.bHideCloseIcon;
		record.close.disabled = !!(busy || p.bCancelDisabled);
		record.bar.hidden = !!p.bHideCloseIcon;
		dialog.style.width = p.bAllowFullSize ? "calc(100% - 24px)" : "520px";
		dialog.style.height = p.bAllowFullSize ? "calc(100% - 24px)" : "fit-content";
		dialog.style.borderColor = p.bDestructiveWarning ? "#e99b68" : "#526477";
		const heading = record.body.querySelector("[data-framey-dialog-heading]");
		if (heading) {
			if (!heading.id) heading.id = record.id + "-heading";
			dialog.setAttribute("aria-labelledby", heading.id);
		} else {
			dialog.removeAttribute("aria-labelledby");
			dialog.setAttribute("aria-label", record.title);
		}
		for (const button of record.body.querySelectorAll("[data-framey-dialog-action]")) {
			const action = button.dataset.frameyDialogAction;
			button.disabled = !!(
				busy || (action === "ok" ? p.bOKDisabled : action === "middle" ? p.bMiddleDisabled : p.bCancelDisabled)
			);
		}
	}
	function finishOneDialog(record) {
		if (record.closed) return;
		record.closed = true;
		const index = dialogs.indexOf(record);
		if (index !== -1) dialogs.splice(index, 1);
		record.dialog.ownerDocument.title = dialogs.at(-1)?.title ?? dialogBaseTitle;
		try {
			safely(() => closeMenus(record.dialog));
			safely(() => record.root?.unmount());
			record.root = null;
			record.close.onclick = null;
			record.dialog.oncancel = null;
			record.dialog.onclick = null;
			record.dialog.onclose = null;
			if (record.dialog.open) record.dialog.close();
			record.dialog.remove();
			const focus = record.focus?.isConnected ? record.focus : record.fallbackFocus;
			if (!isDisposed() && focus?.isConnected && (!dialogs.length || dialogs.at(-1).dialog.contains(focus)))
				focus.focus({ preventScroll: true });
		} finally {
			record.resolve();
			if (record.onClosed) safely(record.onClosed);
			publish();
		}
	}
	function finishDialog(record) {
		const index = dialogs.indexOf(record);
		if (index === -1) return;
		finishOneDialog(record);
	}
	function initialDialogDismiss(record) {
		if (record.closed || !record.chain || record.closePending) return;
		record.closePending = true;
		refreshDialog(record);
		const generation = record.generation;
		const ownsClose = () => !record.closed && record.chain && generation === record.generation;
		const finish = () => {
			if (ownsClose()) finishDialog(record);
		};
		const failed = error => {
			if (!ownsClose()) return;
			recordError(error);
			finish();
		};
		try {
			const result = record.originalClose?.();
			if (result?.then) Promise.resolve(result).then(finish, failed);
			else finish();
		} catch (error) {
			failed(error);
		}
	}
	function closeFromModalRoot(record, props) {
		if (record?.closed) return;
		if (typeof props.closeModal === "function") props.closeModal();
		else if (record?.chain) initialDialogDismiss(record);
	}
	function runDialogAction(record, callback, after) {
		if (record && (record.closed || record.actionPending || record.closePending)) return;
		if (record) {
			record.actionPending = true;
			refreshDialog(record);
		}
		const generation = record?.generation;
		const ownsAction = () => !record || (!record.closed && record.generation === generation);
		const failed = error => {
			if (!ownsAction()) return;
			recordError(error);
			if (record && !record.closed) {
				record.actionPending = false;
				refreshDialog(record);
			}
		};
		const done = () => {
			if (!ownsAction()) return;
			if (record) record.actionPending = false;
			try {
				after();
			} catch (error) {
				recordError(error);
			}
			if (record && !record.closed) refreshDialog(record);
		};
		try {
			const result = callback?.();
			if (result?.then) Promise.resolve(result).then(done, failed);
			else done();
		} catch (error) {
			failed(error);
		}
	}
	function cancelDialog(record, reason, props = record.config || {}) {
		if (record.closed || props.bCancelDisabled || (reason === "backdrop" && props.bDisableBackgroundDismiss)) return;
		const callback = reason === "escape" ? props.onEscKeypress || props.onCancel : props.onCancel;
		runDialogAction(record, callback, () => closeFromModalRoot(record, props));
	}
	/* Around what a dialog shows, and says when it was drawn: Steam's drawing does that a moment after it was asked. Only
	 * then are its heading and its safe button there. */
	function Drawn({ record, children }) {
		const R = view().React;
		R.useLayoutEffect(() => {
			refreshDialog(record);
			if (dialogs.at(-1) !== record || record.closed) return;
			const safe = record.body.querySelector('[data-framey-dialog-action="cancel"]:not(:disabled)') || record.close;
			if (!safe.hidden && !safe.disabled) safe.focus({ preventScroll: true });
		}, []);
		return R.createElement(dialogContext.Provider, { value: record }, children);
	}
	function renderDialog(record, element, initial) {
		const R = view().React;
		let content = element;
		if (
			initial &&
			R.isValidElement(element) &&
			(typeof element.type === "function" || typeof element.type === "object")
		)
			content = R.cloneElement(element, { closeModal: () => initialDialogDismiss(record) });
		content = routes.provide(record.routeState, content);
		record.root = R && view().ReactDOM.createRoot(record.body);
		try {
			record.root.render(R.createElement(Drawn, { record }, content));
			active();
			refreshDialog(record);
		} catch (error) {
			failRuntime(error);
			throw error;
		}
	}
	function showModal(element, parent, props = {}) {
		active();
		if (closingAll) throw new Error("This page is closing");
		const doc = routes.outside?.place() ?? page();
		if (!doc) {
			if (!routes.outside?.refused("dialogs.closedPage")) return unsupported("dialogs.closedPage");
			return Object.freeze({ Close() {}, Update() {}, ClosedPromise: Promise.resolve() }); // As one that was closed.
		}
		/* Over Steam's window it is the same whichever window of Steam's was named. */
		let owned =
			routes.outside?.under(parent) !== undefined || [realm(), doc.defaultView, doc, undefined, null].includes(parent);
		try {
			owned ||= parent?.ownerDocument === doc;
		} catch {
			return unsupported("dialogs.externalParent");
		}
		if (!owned) return unsupported("dialogs.externalParent");
		if (!props || typeof props !== "object" || Array.isArray(props))
			throw new TypeError("Dialog options must be an object");
		const onClosed = typeof props.fnOnClose === "function" ? props.fnOnClose : null;
		// A size, a window of its own and whatever else Framey does not know is a wish: noted, and the pop-up opens.
		for (const key of Object.keys(props)) {
			if (["strTitle", "bNeverPopOut"].includes(key) || (key === "fnOnClose" && onClosed)) continue;
			if (["bForcePopOut", "bHideMainWindowForPopouts", "bHideActionIcons"].includes(key) && !props[key]) continue;
			if (props[key] != null) missing("dialogs." + key);
		}
		active(); // Whoever hears of a missing part may have closed the plugin.
		if (props.strTitle != null && (typeof props.strTitle !== "string" || props.strTitle.length > 200))
			throw new TypeError("Dialog document title must be bounded text");
		if (dialogs.length >= 8) return unsupported("dialogs.limit");
		const dialog = doc.createElement("dialog"),
			bar = doc.createElement("div"),
			close = doc.createElement("button"),
			body = doc.createElement("div");
		const previousTitle = doc.title,
			title = props.strTitle || name + " dialog";
		dialog.dataset.frameyPluginDialog = "true";
		dialog.style.cssText =
			"box-sizing:border-box;position:fixed;inset:0;margin:auto;width:520px;height:fit-content;max-width:calc(100% - 24px);max-height:calc(100% - 24px);border:1px solid #526477;border-radius:8px;padding:0;background:#0e141b;color:#e6edf4;overflow:hidden;flex-direction:column";
		bar.style.cssText = "display:flex;justify-content:flex-end;padding:8px 8px 0;flex:none";
		body.style.cssText =
			"padding:12px 16px 16px;min-width:0;min-height:0;flex:1;display:flex;flex-direction:column;overflow:auto";
		close.type = "button";
		close.textContent = "Close";
		bar.append(close);
		dialog.append(bar, body);
		let resolve;
		const ClosedPromise = new Promise(done => (resolve = done));
		const route = routes.owner();
		const record = {
			id: "fy-plugin-dialog-" + ++dialogSequence,
			dialog,
			bar,
			close,
			body,
			resolve,
			ClosedPromise,
			title,
			previousTitle,
			focus: doc.activeElement,
			fallbackFocus: dialogs.at(-1)?.fallbackFocus || dialogs.at(-1)?.focus || null,
			routeOwner: route.modal,
			routeState: route.state,
			root: null,
			closed: false,
			chain: true,
			generation: 0,
			config: null,
			actionPending: false,
			closePending: false,
			onClosed,
			originalClose: typeof element?.props?.closeModal === "function" ? element.props.closeModal : null,
		};
		close.onclick = () => cancelDialog(record, "cancel");
		dialog.oncancel = event => {
			event.preventDefault();
			cancelDialog(record, "escape");
		};
		dialog.onclick = event => {
			if (event.target !== dialog) return;
			const bounds = dialog.getBoundingClientRect();
			if (
				event.clientX < bounds.left ||
				event.clientX > bounds.right ||
				event.clientY < bounds.top ||
				event.clientY > bounds.bottom
			)
				cancelDialog(record, "backdrop");
		};
		dialog.onclose = () => finishDialog(record);
		if (!dialogs.length) dialogBaseTitle = doc.title;
		dialogs.push(record);
		doc.body.append(dialog);
		doc.title = title;
		try {
			dialog.showModal();
			dialog.style.display = "flex";
			renderDialog(record, element, true);
		} catch (error) {
			finishDialog(record);
			throw error;
		}
		publish();
		return Object.freeze({
			Close: () => finishDialog(record),
			ClosedPromise,
			Update(next) {
				active();
				if (record.closed) throw new Error("Dialog is closed");
				record.chain = false;
				record.originalClose = null;
				record.closePending = false;
				record.actionPending = false;
				record.generation++;
				safely(() => closeMenus(record.dialog));
				safely(() => record.root?.unmount());
				record.root = null;
				record.config = null;
				if (!record.closed) renderDialog(record, next, false);
			},
		});
	}
	const components = () => {
		const R = view().React,
			h = R.createElement;
		dialogContext = R.createContext(null);
		const dialogContainer = (name, heading) =>
			R.forwardRef((p, ref) =>
				h(
					"div",
					{
						...p,
						ref,
						className: ["fy-decky-" + name, p.className].filter(Boolean).join(" "),
						...(heading ? { role: "heading", "aria-level": heading, "data-framey-dialog-heading": "true" } : {}),
					},
					p.children,
				),
			);
		const DialogHeader = dialogContainer("DialogHeader", 2);
		const ModalRoot = p => {
			const record = R.useContext(dialogContext);
			R.useLayoutEffect(() => {
				if (!record) return;
				for (const key of Object.keys(p))
					if (
						![
							"children",
							"onCancel",
							"closeModal",
							"onOK",
							"onEscKeypress",
							"className",
							"modalClassName",
							"style",
							"bAllowFullSize",
							"bDestructiveWarning",
							"bDisableBackgroundDismiss",
							"bHideCloseIcon",
							"bOKDisabled",
							"bCancelDisabled",
							"onMiddleButton",
							"strTitle",
							"strDescription",
							"strOKButtonText",
							"strCancelButtonText",
							"strMiddleButtonText",
							"bAlertDialog",
							"bMiddleDisabled",
						].includes(key)
					)
						missing("dialogs.ModalRoot." + key);
				record.config = p;
				refreshDialog(record);
				return () => {
					if (record.config === p) record.config = null;
				};
			}, [record, p]);
			return h(
				"div",
				{ className: ["fy-decky-ModalRoot", p.className, p.modalClassName].filter(Boolean).join(" "), style: p.style },
				p.children,
			);
		};
		const ConfirmModal = p => {
			const record = R.useContext(dialogContext);
			const action = callback => runDialogAction(record, callback, () => closeFromModalRoot(record, p));
			return h(
				ModalRoot,
				p,
				p.strTitle != null ? h(DialogHeader, null, p.strTitle) : null,
				p.strDescription != null ? h("div", { className: "fy-decky-DialogBodyText" }, p.strDescription) : null,
				h("div", { className: "fy-decky-DialogBody" }, p.children),
				h(
					"div",
					{ className: "fy-decky-DialogFooter" },
					h(
						"button",
						{
							type: "button",
							"data-framey-dialog-action": "ok",
							disabled: p.bOKDisabled,
							onClick: () => action(p.onOK),
						},
						p.strOKButtonText ?? "OK",
					),
					!p.bAlertDialog && p.onMiddleButton
						? h(
								"button",
								{
									type: "button",
									"data-framey-dialog-action": "middle",
									disabled: p.bMiddleDisabled,
									onClick: () => action(p.onMiddleButton),
								},
								p.strMiddleButtonText ?? "More",
							)
						: null,
					!p.bAlertDialog
						? h(
								"button",
								{
									type: "button",
									"data-framey-dialog-action": "cancel",
									disabled: p.bCancelDisabled,
									onClick: () => (record ? cancelDialog(record, "cancel", p) : action(p.onCancel)),
								},
								p.strCancelButtonText ?? "Cancel",
							)
						: null,
				),
			);
		};
		return {
			showModal,
			ModalRoot,
			ConfirmModal,
			DialogHeader,
			DialogSubHeader: dialogContainer("DialogSubHeader", 3),
			DialogBody: dialogContainer("DialogBody"),
			DialogBodyText: dialogContainer("DialogBodyText"),
			DialogFooter: dialogContainer("DialogFooter"),
			DialogLabel: dialogContainer("DialogLabel"),
			DialogControlsSection: dialogContainer("DialogControlsSection"),
			DialogControlsSectionHeader: dialogContainer("DialogControlsSectionHeader", 3),
		};
	};
	return Object.freeze({
		components,
		count: () => dialogs.length,
		finishOwnedBy(modal) {
			for (const dialog of [...dialogs].reverse()) if (dialog.routeOwner === modal) finishDialog(dialog);
		},
		/* `doc`: only those that stand in this page. */
		closeAll(doc) {
			closingAll = true; // An fnOnClose may open the next pop-up, and nobody would close that one.
			try {
				for (const it of [...dialogs].reverse()) if (!doc || it.dialog.ownerDocument === doc) finishDialog(it);
			} finally {
				closingAll = false;
			}
		},
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyDialogs };
