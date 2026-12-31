type FrameyUnsubscribe = () => void;
type FrameyLogLevel = "debug" | "info" | "warning" | "error";
type FrameyPageMode = "panel" | "full";
type FrameyMountZone = "corner" | "overlay" | "bar";
type FrameyTranslationVars = Readonly<Record<string, string | number>>;

interface FrameyErrorResult {
  error: string;
  code?: string;
}

type FrameyResult<T> = T | FrameyErrorResult;

interface FrameyApiError extends Error {
  code?: string;
}

type FrameySteamReadOperation = "visibleApps" | "app" | "focus";
type FrameySteamSource = "steam-appstore-cache" | "steam-focus-cache";
type FrameySteamFocusValue = string | number | null;

/** Raw cached Steam categories; null means missing, and numbers are not rating labels. */
interface FrameySteamApp {
  readonly appId: number;
  readonly steamDeckCategory: number | null;
  readonly steamOsCategory: number | null;
  readonly steamMachineCategory: number | null;
  readonly steamFrameCategory: number | null;
}

/** The visible library snapshot is bounded to 4096 records, not all owned or running apps. */
interface FrameySteamVisibleAppsSnapshot {
  readonly status: "empty" | "present" | "partial";
  readonly apps: readonly FrameySteamApp[];
  readonly visibleCount: number;
  readonly truncated: boolean;
}

type FrameySteamAppSnapshot =
  | { readonly status: "not_found"; readonly app: null }
  | { readonly status: "present" | "partial"; readonly app: FrameySteamApp };

/** Window focus scalars; these do not establish a running app or current scene. */
interface FrameySteamFocusSnapshot {
  readonly status: "empty" | "present";
  readonly focusedAppId: FrameySteamFocusValue;
  readonly focusedWindowId: FrameySteamFocusValue;
  readonly focusedOverlayAppId: FrameySteamFocusValue;
  readonly focusedOverlayPid: FrameySteamFocusValue;
}

interface FrameySteamReadReply<Data, Source extends FrameySteamSource> {
  readonly ok: true;
  readonly available: true;
  readonly source: Source;
  readonly data: Data;
}

interface FrameySteam {
  /** Fixed cached reads only. Unavailable, unauthorized and stale reads reject with a code. */
  read(
    operation: "visibleApps",
    args?: Readonly<Record<string, never>>,
  ): Promise<FrameySteamReadReply<FrameySteamVisibleAppsSnapshot, "steam-appstore-cache">>;
  read(
    operation: "app",
    args: { readonly appId: number },
  ): Promise<FrameySteamReadReply<FrameySteamAppSnapshot, "steam-appstore-cache">>;
  read(
    operation: "focus",
    args?: Readonly<Record<string, never>>,
  ): Promise<FrameySteamReadReply<FrameySteamFocusSnapshot, "steam-focus-cache">>;
  /** Opens a named place, only within five seconds after a press on this plugin. Rejects with a code. */
  open(place: "library" | "downloads" | "settings"): Promise<FrameySteamOpened>;
  open(place: "game" | "store", options: { readonly appId: number }): Promise<FrameySteamOpened>;
  /** One of Steam's own messages, also while Framey is closed. Steam's settings decide whether it is seen. */
  notify(message: FrameySteamMessage): Promise<{ requested: true }>;
}

interface FrameySteamMessage {
  title?: string;
  body?: string;
}

interface FrameySteamOpened {
  /** True when Steam's page went there, false when nothing changed, null when Steam did not say. */
  readonly opened: boolean | null;
}

interface FrameyCompatModuleLease {
  readonly root: string;
  readonly entry: string;
  readonly token: string;
  readonly ttl: 600;
}

interface FrameyCompatModules {
  /**
   * Gets the current instance's lease. Each new graph adapter must use {fresh:true} once;
   * this local option retires an earlier incarnation and never enters the native payload.
   */
  issue(options?: { readonly fresh: true }): Promise<FrameyCompatModuleLease>;
  /** Renews only this API instance's live owned token. Expired leases require a fresh issue. */
  touch(token: string): Promise<{ readonly renewed: true; readonly ttl: 600 }>;
  revoke(token: string): Promise<{ readonly revoked: true }>;
}

interface FrameyCompat {
  /**
   * Native module graph leases have a 600-second lifetime and a private 240-second heartbeat.
   * A long sleep can expire the lease. The plugin-local compat.modules.lost event carries only
   * {code}, without graph identity; discard the current graph and acquire a fresh lease.
   */
  readonly modules: FrameyCompatModules;
}

type FrameyCatalogCompatibilityStatus = "compatible" | "incompatible" | "unverified";
type FrameyDeckyBinaryFormat = "ELF" | "PE" | "Mach-O";
type FrameyDeckyBinaryArchitecture = "aarch64" | "x86_64" | "x86" | "arm" | "unknown";
type FrameyDeckyArchiveArchitecture = "unknown" | "mixed" | "aarch64" | "x86_64" | "other";
type FrameyDeckyArchitectureStatus = "unverified" | "incompatible" | "evidence_only";

interface FrameyDeckyNativeBinary {
  path: string;
  format: FrameyDeckyBinaryFormat;
  architecture: FrameyDeckyBinaryArchitecture;
}

interface FrameyDeckyCatalogSource {
  id: "decky_stable" | "decky_testing";
  label: string;
  url: string;
  format: "decky";
}

/** One program that Framey would fetch from its maker. */
interface FrameyDeckyProgramNeed {
  path: string;
  name: string;
  host: string;
  sha256: string;
  /** How much is downloaded, or null when nobody says it. */
  bytes: number | null;
}

interface FrameyDeckyPrograms {
  why: string;
  needs: FrameyDeckyProgramNeed[];
  left: string[];
  words: string[];
}

interface FrameyDeckyArchiveAssessment {
  state: "port_required";
  status: "incompatible";
  label: string;
  architecture: FrameyDeckyArchiveArchitecture;
  architecture_status: FrameyDeckyArchitectureStatus;
  root_required: boolean;
  native_binaries: FrameyDeckyNativeBinary[];
  native_binary_count: number;
  native_binaries_truncated: boolean;
  /** Scripts in the package that may run after an import. */
  own_scripts: number;
  /** Whether its helper changes Steam's own pages by itself. Such a package is not imported. */
  steam_door: boolean;
  /** Its programs: why the package is refused, what Framey would fetch, what stays off, and the words about it. */
  programs: FrameyDeckyPrograms;
  target_platform: string;
  runtime_verified: false;
  basis: "static_package_inspection";
  has_frontend: boolean;
  has_backend: boolean;
  flags: string[];
  dependencies: string[];
  hardware_assumptions: string[];
  reasons: string[];
  warnings: string[];
  verified_sha256: true;
  bytes: number;
  /** All its files together, once unpacked. */
  unpacked_bytes: number;
  files: number;
  not_executed: true;
}

interface FrameyDeckyAssessmentReply {
  id: string;
  format: "decky";
  read_only: true;
  version: string;
  hash: string;
  source: FrameyDeckyCatalogSource;
  artifact: string;

  identity: string;
  version_identity: string;
  checked_at: number;
  downloaded_at: number;
  assessment: FrameyDeckyArchiveAssessment;
}

type FrameyDeckyAssessmentResult = FrameyResult<FrameyDeckyAssessmentReply>;

interface FrameyRuntime {
  readonly framey: string;
  readonly api: number;
  readonly platform: string;
  readonly lang: string;
  readonly plugin: string;
  readonly version: string;
}

interface FrameyEventInfo {
  name: string;
  /** Events lost since the last one that arrived. Your plugin's log names what your backend could not send. */
  dropped: number;
  open: boolean;
  tab: string;
}

type FrameyEventHandler<T = unknown> = (payload: T, info: FrameyEventInfo) => void;

/** A name has 1 to 40 characters: A-Z, a-z, 0-9, dot, dash and underscore. Any other never arrives. */
interface FrameyEvents {
  on<T = unknown>(name: string, fn: FrameyEventHandler<T>): FrameyUnsubscribe;
  once<T = unknown>(name: string, fn: FrameyEventHandler<T>): FrameyUnsubscribe;
  off<T = unknown>(name: string, fn: FrameyEventHandler<T>): void;
}

interface FrameyNotifyAction {
  id: string;
  label: string;
}

interface FrameyNotifyOptions {
  title?: string;
  body?: string;
  icon?: string;
  duration?: number;
  actions?: FrameyNotifyAction[];
  onaction?: (actionId: string) => void;
  onclose?: (reason: "timeout" | "dismiss" | "action" | "dropped") => void;
}

interface FrameyNotification {
  id: number;
  dismiss(): void;
}

interface FrameyApiI18n {
  add(lang: string, dict: Readonly<Record<string, string>>): number;
  load(lang: string): Promise<boolean>;
}

interface FrameyFetchOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE" | "HEAD";
  headers?: Record<string, string>;
  body?: string;
  /** A file or bytes as base64, instead of `body`. */
  body_b64?: string;
  max_bytes?: number;
  timeout?: number;
}

interface FrameyFetchResult {
  status: number;
  headers: Record<string, string>;
  text: string | null;
  b64: string | null;
  bytes: number;
  truncated: boolean;
  path: null;
}

interface FrameyUiButtonOptions {
  label: string;

  onclick?: (event: MouseEvent | KeyboardEvent) => void;
  disabled?: boolean;
  primary?: boolean;
  css?: string;
}

interface FrameyUiToggleOptions {
  label: string;
  value?: boolean;
  onchange?: (value: boolean) => void;
  disabled?: boolean;
}

interface FrameyUiSliderOptions {
  label: string;
  min?: number;
  max?: number;
  step?: number;
  value?: number;
  oninput?: (value: number) => void;
  onchange?: (value: number) => void;
  disabled?: boolean;
  format?: (value: number) => string;
}

type FrameyUiListId = string | number;
type FrameyUiListSelection = FrameyUiListId | FrameyUiListId[] | null;

interface FrameyUiListItem {
  id?: FrameyUiListId;
  label: string;
  sub?: string;
  disabled?: boolean;
}

interface FrameyUiListOptions {
  items?: FrameyUiListItem[];
  selected?: FrameyUiListSelection;
  onselect?: (value: FrameyUiListSelection) => void;
  multi?: boolean;
  empty?: string;
}

interface FrameyUiSingleListOptions extends Omit<
  FrameyUiListOptions,
  "selected" | "onselect" | "multi"
> {
  selected?: FrameyUiListId | null;
  onselect?: (value: FrameyUiListId | null) => void;
  multi?: false;
}

interface FrameyUiMultiListOptions extends Omit<FrameyUiListOptions, "onselect" | "multi"> {
  onselect?: (value: FrameyUiListId[]) => void;
  multi: true;
}

interface FrameyUiControl extends HTMLDivElement {
  disabled: boolean;
}

interface FrameyUiToggle extends FrameyUiControl {
  value: boolean;
}

interface FrameyUiSlider extends FrameyUiControl {
  value: number;
}

interface FrameyUiList extends HTMLDivElement {
  readonly selected: FrameyUiListSelection;
  setItems(items: FrameyUiListItem[]): void;
}

interface FrameyUiSingleList extends FrameyUiList {
  readonly selected: FrameyUiListId | null;
}

interface FrameyUiMultiList extends FrameyUiList {
  readonly selected: FrameyUiListId[];
}

/** An item of a newer control. A plain word is its own id and label. */
type FrameyUiItem = FrameyUiListId | FrameyUiListItem;

interface FrameyUiDropdownOptions {
  label?: string;
  items: FrameyUiItem[];
  value?: FrameyUiListId | null;
  placeholder?: string;
  disabled?: boolean;
  onchange?: (value: FrameyUiListId) => void;
}

interface FrameyUiDropdown extends FrameyUiControl {
  label: string;
  value: FrameyUiListId | null;
  items: FrameyUiItem[];
  placeholder: string;
}

interface FrameyUiTextCommon {
  label?: string;
  placeholder?: string;
  /** The most letters, or for a number the highest one. */
  max?: number;
  disabled?: boolean;
}

interface FrameyUiTextOptions extends FrameyUiTextCommon {
  kind?: "text" | "password";
  value?: string | null;
  /** More than one makes a field for longer text. */
  lines?: number;
  /** Returns what is wrong, in words for the person, or nothing. */
  check?: (value: string) => string | null | undefined | void;
  /** While the person types. */
  oninput?: (value: string) => void;
  /** Once, when they press Enter or leave the field, and only if it is right. */
  onchange?: (value: string) => void;
}

interface FrameyUiNumberOptions extends FrameyUiTextCommon {
  kind: "number";
  value?: number | null;
  min?: number;
  check?: (value: number | null) => string | null | undefined | void;
  oninput?: (value: number | null) => void;
  onchange?: (value: number | null) => void;
}

interface FrameyUiText<Value = string> extends FrameyUiControl {
  label: string;
  value: Value;
  placeholder: string;
}

interface FrameyUiProgressOptions {
  label?: string;
  /** Nothing, or no number, means: working, no idea how long. */
  value?: number | null;
  /** The value when it is done. 100 unless you say otherwise. */
  max?: number;
  note?: string;
}

interface FrameyUiProgress extends HTMLDivElement {
  label: string;
  value: number | null;
  max: number;
  note: string;
}

interface FrameyUiSpinner extends HTMLDivElement {
  label: string;
}

interface FrameyUiTab {
  id?: FrameyUiListId;
  label: string;
  disabled?: boolean;
  /** Draws what is inside, each time the tab is opened. */
  render: (box: HTMLDivElement) => void | Promise<void>;
}

interface FrameyUiTabsOptions {
  label?: string;
  items: FrameyUiTab[];
  value?: FrameyUiListId;
  onchange?: (value: FrameyUiListId) => void;
}

interface FrameyUiTabs extends HTMLDivElement {
  label: string;
  value: FrameyUiListId;
  items: FrameyUiTab[];
}

interface FrameyUiQuestion {
  title: string;
  text?: string;
  yes?: string;
  no?: string;
  /** For what cannot be undone: a red answer, and the focus on the other one. */
  danger?: boolean;
}

interface FrameyUiMenuItem {
  id: FrameyUiListId;
  label?: string;
  sub?: string;
  disabled?: boolean;
  /** Red words, for what cannot be undone. */
  danger?: boolean;
}

interface FrameyUiMenuOptions {
  title?: string;
  items: Array<string | number | FrameyUiMenuItem>;
}

interface FrameyUiCheckOptions {
  label: string;
  value?: boolean;
  disabled?: boolean;
  onchange?: (value: boolean) => void;
}

interface FrameyUiValue extends HTMLDivElement {
  label: string;
  value: string | number | null;
}

interface FrameyUiOrderOptions {
  label?: string;
  items: FrameyUiItem[];
  /** The ids in their order. Ids that are gone are left out, new ones go to the end. */
  value?: FrameyUiListId[] | null;
  disabled?: boolean;
  onchange?: (value: FrameyUiListId[]) => void;
}

interface FrameyUiOrder extends FrameyUiControl {
  label: string;
  value: FrameyUiListId[];
  items: FrameyUiItem[];
}

interface FrameyUiColorOptions {
  label?: string;
  /** Written as "#5585ff". */
  value?: string | null;
  /** Your own colours instead of Framey's, and no mixing: "#5585ff" or {id: "#5585ff", label}. */
  items?: (string | { id: string; label?: string })[];
  disabled?: boolean;
  onchange?: (value: string) => void;
}

interface FrameyUiColor extends FrameyUiControl {
  label: string;
  value: string | null;
}

interface FrameyUi {
  button(options: FrameyUiButtonOptions): FrameyUiControl;
  toggle(options: FrameyUiToggleOptions): FrameyUiToggle;
  slider(options: FrameyUiSliderOptions): FrameyUiSlider;
  list(options: FrameyUiMultiListOptions): FrameyUiMultiList;
  list(options?: FrameyUiSingleListOptions): FrameyUiSingleList;
  list(options: FrameyUiListOptions): FrameyUiList;
  group(...children: (Node | string)[]): HTMLDivElement;
  dropdown(options: FrameyUiDropdownOptions): FrameyUiDropdown;
  tabs(options: FrameyUiTabsOptions): FrameyUiTabs;
  /** Takes what tabs takes. */
  sections(options: FrameyUiTabsOptions): FrameyUiTabs;
  text(options: FrameyUiNumberOptions): FrameyUiText<number | null>;
  text(options?: FrameyUiTextOptions): FrameyUiText;
  /** True only for a press on yes. Fails when your page is not on the screen, or when you ask the same yet again right after two noes. */
  ask(question: FrameyUiQuestion): Promise<boolean>;
  /** The id that was pressed, or null. Fails when your page is not on the screen, or when it opens yet again right after two noes. */
  menu(options: FrameyUiMenuOptions): Promise<FrameyUiListId | null>;
  check(options: FrameyUiCheckOptions): FrameyUiToggle;
  order(options: FrameyUiOrderOptions): FrameyUiOrder;
  color(options?: FrameyUiColorOptions): FrameyUiColor;
  value(options?: { label?: string; value?: string | number | null }): FrameyUiValue;
  progress(options?: FrameyUiProgressOptions): FrameyUiProgress;
  spinner(options?: { label?: string }): FrameyUiSpinner;
  focus(element: HTMLElement | null | undefined): void;
}

interface FrameyPageContext {
  id: string;
  plugin: string;
  mode: FrameyPageMode;
  api: FrameyApi;
  close(): void;
}

interface FrameyPageOptions {
  id: string;
  title?: string;
  mode?: FrameyPageMode;

  render(box: HTMLElement, ctx: FrameyPageContext): void;
  onclose?: () => void;
}

interface FrameyPageHandle {
  open(): boolean;
  close(): boolean;
  remove(): boolean;
}

interface FrameyPageInfo {
  id: string;
  key: string;
  title: string;
  mode: FrameyPageMode;
  open: boolean;
}

interface FrameyPages {
  register(options: FrameyPageOptions): FrameyResult<FrameyPageHandle>;
  open(id: string): boolean;
  close(): void;
  list(): FrameyPageInfo[];
}

interface FrameyMountOptions {
  render(element: HTMLElement): void;
  zone?: FrameyMountZone;
}

interface FrameyMountHandle {
  el: HTMLDivElement;
  unmount(): void;
}

interface FrameyGlobalZones {
  mount(id: string, options: FrameyMountOptions): FrameyResult<FrameyMountHandle>;
}

interface FrameyTargetSuccess {
  ok: true;
}

interface FrameyTarget {
  css(key: string, text: string): Promise<FrameyResult<FrameyTargetSuccess>>;
  js(key: string, code: string, teardown?: string): Promise<FrameyResult<FrameyTargetSuccess>>;
  remove(key?: string): Promise<FrameyResult<FrameyTargetSuccess>>;
}

interface FrameyPickOptions {
  root?: string;
  path?: string;
  exts?: string[];
  title?: string;
}

interface FrameyPickResult {
  root: string;
  path: string;
  name?: string;
}

interface FrameyPickFileResult extends FrameyPickResult {
  name: string;
}

interface FrameyPickFolderResult extends FrameyPickResult {
  name?: never;
}

interface FrameyChooseOptions {
  /** A folder. Without it, a file. */
  folder?: boolean;
  /** Several files of one folder. */
  several?: boolean;
  /** Also to change it. The page says so while the person chooses. */
  write?: boolean;
  types?: string[];
  hidden?: boolean;
  /** The `root` of an earlier pick. */
  start?: string;
}
interface FrameyPicked {
  root: string;
  /** Empty for a folder. */
  path: string;
  name: string;
}
interface FrameyKept {
  root: string;
  name: string;
  write: boolean;
  /** False while it is not there, for example on a card that is out. */
  here: boolean;
  files?: string[];
}
interface FrameyListed {
  root: string;
  path: string;
  parent: string | null;
  entries: { name: string; type: "dir" | "file"; size: number | null; mtime: number | null }[];
  truncated: boolean;
}
interface FrameyRead {
  text?: string;
  b64?: string;
  bytes: number;
  size: number;
  truncated: boolean;
}
interface FrameyFiles {
  /** The person looks for a file or folder, and what they press is what this plugin may use from then on.
      `null` means that they left. */
  choose(options?: FrameyChooseOptions): Promise<FrameyPicked[] | null>;
  kept(): Promise<FrameyKept[]>;
  list(
    root: string,
    path?: string,
    options?: { hidden?: boolean; dirs_only?: boolean; exts?: string[]; limit?: number },
  ): Promise<FrameyListed>;
  read(
    root: string,
    path: string,
    options?: { from?: number; max_bytes?: number },
  ): Promise<FrameyRead>;
  write(
    root: string,
    path: string,
    content: string | { b64: string },
  ): Promise<{ ok: true; bytes: number }>;
}

interface FrameyApi {
  readonly id: string;
  readonly runtime: FrameyRuntime;
  readonly visible: boolean;
  /** True while one of this plugin's own pages is on the screen. */
  readonly shown: boolean;
  readonly lang: string;
  readonly events: FrameyEvents;
  readonly i18n: FrameyApiI18n;
  readonly steam: FrameySteam;
  readonly compat: FrameyCompat;
  timeout(fn: () => void, ms: number): number;
  interval(fn: () => void, ms: number): number;
  clear(handle: number): void;
  on<K extends keyof HTMLElementEventMap>(
    target: HTMLElement,
    type: K,
    fn: (event: HTMLElementEventMap[K]) => void,
    options?: boolean | AddEventListenerOptions,
  ): FrameyUnsubscribe;
  on<K extends keyof DocumentEventMap>(
    target: Document,
    type: K,
    fn: (event: DocumentEventMap[K]) => void,
    options?: boolean | AddEventListenerOptions,
  ): FrameyUnsubscribe;
  on<K extends keyof WindowEventMap>(
    target: Window,
    type: K,
    fn: (event: WindowEventMap[K]) => void,
    options?: boolean | AddEventListenerOptions,
  ): FrameyUnsubscribe;
  on(
    target: EventTarget,
    type: string,
    fn: EventListenerOrEventListenerObject,
    options?: boolean | AddEventListenerOptions,
  ): FrameyUnsubscribe;

  cleanup(fn: () => void): FrameyUnsubscribe;

  call<T = unknown>(method: string, arg?: unknown, timeoutMs?: number): Promise<FrameyResult<T>>;
  raf(fn: (time: number) => void): number;
  notify(options: FrameyNotifyOptions): FrameyNotification;
  onVisible(fn: (visible: boolean) => void): FrameyUnsubscribe;
  /** Tells the plugin when its own page goes on or off the screen. Stop timers and refreshing while it is off. */
  onShown(fn: (shown: boolean) => void): FrameyUnsubscribe;
  t(key: string, vars?: FrameyTranslationVars): string;
  /** Requests the native HTTPS handler; does not confirm page visibility. */
  openURL(url: string): Promise<{ requested: true }>;
  /** Takes `https` addresses, and `home://<key>/<path>` for a device at home that the person let this plugin use. */
  fetch(url: string, options?: FrameyFetchOptions): Promise<FrameyFetchResult>;
  /** Devices in the person's home network, named under `home` in plugin.json. */
  readonly home: FrameyHome;
  /** `root` may also be one that the person picked. */
  resource(
    root: "data" | "runtime" | `picked-${string}`,
    path: string,
    ttl?: number,
  ): Promise<string>;
  revoke(url: string): Promise<boolean>;
  log(level: FrameyLogLevel, msg: string): void;
  readonly ui: FrameyUi;
  readonly pages: FrameyPages;
  readonly global: FrameyGlobalZones;
  target(name: string): FrameyTarget;

  pickFile?(options?: FrameyPickOptions): Promise<FrameyPickFileResult | null>;
  pickFolder?(options?: FrameyPickOptions): Promise<FrameyPickFolderResult | null>;
  /** Files and folders anywhere, once the person picked them. */
  readonly files?: FrameyFiles;
}

type FrameyHomeState =
  "ready" | "not_allowed" | "away" | "changed" | "certificate" | "missing" | "unknown";

interface FrameyHome {
  /** Framey asks the person which device this plugin may use. Call it from a press of a button on your own page.
      `null` means "Not now". The address stays with Framey. */
  choose(key: string): Promise<{ name: string } | null>;
  /** What Framey knows, mostly from your last request. It asks the device nothing, so only a new request finds out
      whether a device that was `missing` is back. */
  state(key: string): Promise<FrameyHomeState>;
}

interface FrameyPlugin {
  id?: string;
  name?: string;
  short?: string;

  render(box: HTMLElement, api: FrameyApi): void;
  dispose?(): void;
}

/** Taken back when it is called. */
type FrameyTakeBack = () => void;
/** May give back a function that runs before Steam takes the box away. */
type FrameyDrawn = void | (() => void) | PromiseLike<void>;

/** What a plugin can put into Steam's own pages, from the file that "steam" names in plugin.json. */
interface FrameyInsideSteam {
  game(draw: (box: HTMLElement, game: { id: number; name: string }) => FrameyDrawn): FrameyTakeBack;
  tab(tab: {
    id: string;
    title: string;
    /** Up to three characters, or a function that draws into a small box. */
    icon?: string | ((box: HTMLElement) => FrameyDrawn);
    draw(box: HTMLElement): FrameyDrawn;
  }): FrameyTakeBack;
}

/** The part of the api that is there in Steam's page too. */
interface FrameyInsideSteamApi {
  readonly id: string;
  call<T = unknown>(method: string, arg?: unknown): Promise<FrameyResult<T>>;
  fetch: FrameyApi["fetch"];
  openURL: FrameyApi["openURL"];
  readonly events: { on<T = unknown>(name: string, fn: (payload: T) => void): FrameyUnsubscribe };
  readonly steam: Pick<FrameySteam, "notify">;
}

interface FrameyInsideSteamPlugin {
  start(steam: FrameyInsideSteam, api: FrameyInsideSteamApi): void | PromiseLike<void>;
  dispose?(): void | PromiseLike<void>;
}

interface FrameyRegisteredPlugin extends FrameyPlugin {
  readonly id: string;
  readonly name: string;
  readonly short: string;
  readonly meta: Readonly<Record<string, unknown>>;
  readonly dead?: true;
}

interface FrameyI18n {
  lang(): string;
  setLang(lang: string): boolean;
  add(plugin: string, lang: string, dict: Readonly<Record<string, string>>): number;
  t(plugin: string, key: string, vars?: FrameyTranslationVars): string;
}

interface FrameyDiagPlugin {
  id: string;
  timers: number;
  intervals: number;
  listeners: number;
  subscriptions: number;
  pages: number;
  globals: number;
  targets: number;
  notifications: number;
  nodes: number;
}

interface FrameyDiag {
  plugins: FrameyDiagPlugin[];
  calls: number;
  notifications: number;
  subs: number;
  heap: number | null;
  untrusted_clicks: number;
}

interface FrameyBinding {
  readonly _meta: Readonly<Record<string, unknown>>;
  register(plugin: FrameyPlugin): FrameyApi;
  /** In the file that "steam" names in plugin.json. */
  register(plugin: FrameyInsideSteamPlugin): void;
  call<T = unknown>(
    _plugin: string,
    method: string,
    arg?: unknown,
    timeoutMs?: number,
  ): Promise<FrameyResult<T>>;
  dispose(): void;
  readonly panelOpen: boolean;
  el(css: string, text?: string): HTMLDivElement;
  button(text: string, css: string, fn: (ev: MouseEvent | KeyboardEvent) => void): HTMLDivElement;
  toast(text: string, ms?: number): void;
  fail(id: string, error: Error): void;
  listen<T = unknown>(name: string, fn: FrameyEventHandler<T>): FrameyUnsubscribe;
  notify(options: FrameyNotifyOptions): FrameyNotification;
  onPanel(fn: (open: boolean) => void): FrameyUnsubscribe;
  lazy(name: "picker" | "dev"): Promise<void>;
  open(tab?: string): void;
  toggle(): void;
  restore(): void;
  redraw(page?: string): void;
}

interface FrameyBuiltinPage {
  render(box: HTMLElement): void | PromiseLike<void>;
}

interface FrameyPanelPage {
  id: string;
  plugin: string;
  name: string;
  short: string;
  leave(): void;
  render(box: HTMLElement): void;
}

interface FrameyGlobal {
  readonly plugins: readonly Readonly<FrameyRegisteredPlugin>[];
  readonly panelOpen: boolean;
  readonly pages: Readonly<Partial<Record<string, FrameyBuiltinPage>>>;
  dev?: { render(box: HTMLElement): Promise<void>; text(): Promise<string> };
  open(tab?: string): void;
  toggle(): void;
  redraw(page?: string): void;
  restore(): void;
  panelPages(): FrameyPanelPage[];
  fail(id: string, error: Error): void;
  readonly i18n: FrameyI18n;
  dispose(id?: string, token?: string): void;
  call<T = unknown>(plugin: string, method: string, arg?: unknown): Promise<FrameyResult<T>>;
  toast(text: string, ms?: number): void;
  el(css: string, text?: string): HTMLDivElement;
  button(text: string, css: string, fn: (ev: MouseEvent | KeyboardEvent) => void): HTMLDivElement;
  lazy(name: "picker" | "dev"): Promise<void>;
  onPanel(fn: (open: boolean) => void): FrameyUnsubscribe;
  notify(options: FrameyNotifyOptions): FrameyNotification;
  diag(): FrameyDiag;
  _panel(open: boolean): void;
}

interface Window {
  readonly Framey: FrameyGlobal;
}

declare const Framey: FrameyBinding;
