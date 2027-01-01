/// <reference path="./framey-ui.d.ts" />
/// <reference path="./framey-decky.d.ts" />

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

type FrameyApiError = Error & { code?: string };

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

/** One of Steam's downloads on this headset. */
interface FrameySteamDownload {
  readonly appId: number;
  /** Empty when Steam does not know it. */
  readonly name: string;
  /** "later": not in Steam's queue, or planned for a time. "paused": also when all downloads are. */
  readonly state: "loading" | "paused" | "waiting" | "later" | "done" | "failed";
  /** How far it is, 0 to 1. */
  readonly part: number;
  /** What is loaded, and how much it is, in bytes. */
  readonly bytes: number;
  readonly total: number;
  /** Bytes a second, only of the one that loads. */
  readonly speed: number;
  /** Until it is through, or null when Steam does not know. */
  readonly seconds: number | null;
  /** When it was done, in seconds since 1970, or null. */
  readonly ended: number | null;
  /** Steam's own short English words for what went wrong, often empty. For your log, not for people. */
  readonly error: string;
}

interface FrameySteamGame {
  readonly appId: number;
  readonly name: string;
}

/** Listening costs something only while your listener is there. At most four pieces of news a second. */
interface FrameySteamDownloads {
  /** Rejects with a code when Steam cannot say. */
  now(): Promise<readonly FrameySteamDownload[]>;
  /** The whole list: at once how it is now, and each time something is different. */
  on(what: "change", fn: (all: readonly FrameySteamDownload[]) => void): FrameyUnsubscribe;
  /** What happens from now on. Going on after a pause is not "begun". */
  on(what: "begun" | "done" | "failed", fn: (one: FrameySteamDownload) => void): FrameyUnsubscribe;
}

/** The games that run on this headset, also those that are not from Steam's store. */
interface FrameySteamGames {
  now(): Promise<readonly FrameySteamGame[]>;
  on(what: "change", fn: (all: readonly FrameySteamGame[]) => void): FrameyUnsubscribe;
  on(what: "started" | "ended", fn: (one: FrameySteamGame) => void): FrameyUnsubscribe;
}

interface FrameySteam {
  readonly downloads: FrameySteamDownloads;
  readonly games: FrameySteamGames;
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
  open(place: FrameySteamPlace): Promise<FrameySteamOpened>;
  open(place: "store", options?: { readonly appId?: number }): Promise<FrameySteamOpened>;
  open(
    place: "game" | "achievements" | "controller",
    options: { readonly appId: number },
  ): Promise<FrameySteamOpened>;
  open(
    place: "properties",
    options: { readonly appId: number; readonly page?: string },
  ): Promise<FrameySteamOpened>;
  open(
    place: "library" | "settings" | "quick",
    options?: { readonly page?: string },
  ): Promise<FrameySteamOpened>;
  open(place: "collection", options: { readonly id: string }): Promise<FrameySteamOpened>;
  open(place: "search", options: { readonly text: string }): Promise<FrameySteamOpened>;
  /** One of Steam's own messages, also while Framey is closed. Steam's settings decide whether it is seen. */
  notify(message: FrameySteamMessage): Promise<{ requested: true }>;
}

/** What the headset says of itself. Null, and false for sleep: it cannot be known here. */
interface FrameyHeadsetState {
  /** Whether plugins can hear the headset sleep and wake. */
  sleep: boolean;
  plugged: boolean | null;
  /** 0 to 100, a whole number. */
  charge: number | null;
  /** Whether the internet can be reached. */
  online: boolean | null;
}

interface FrameyHeadset {
  /** The headset waits until your function is through, at most 0.8 seconds for all plugins together. */
  onSleep(fn: () => void | PromiseLike<void>): FrameyUnsubscribe;
  /** With the seconds it slept, or null when that is not known. */
  onWake(fn: (slept: number | null) => void | PromiseLike<void>): FrameyUnsubscribe;
  onPower(fn: (now: Pick<FrameyHeadsetState, "plugged" | "charge">) => void): FrameyUnsubscribe;
  onNetwork(fn: (online: boolean) => void): FrameyUnsubscribe;
  /** Never rejects. */
  state(): Promise<FrameyHeadsetState>;
}

/** The places that need nothing more than their name. The others are in the overloads of open(). */
type FrameySteamPlace =
  | "downloads"
  | "collections"
  | "screenshots"
  | "friends"
  | "invites"
  | "menu"
  | "power"
  | "back"
  | "plugin";

interface FrameySteamMessage {
  title?: string;
  body?: string;
  /** A PNG, JPEG or WebP file in the plugin's folder. Otherwise the plugin's icon. */
  picture?: string;
  /** What a press on the message does. Otherwise it opens the plugin's page. */
  press?: FrameySteamPress;
  /** Runs on a press while the page that sent the message is there. Otherwise `press` counts. */
  onPress?: () => void;
  /** False: none. A number from 1 to 63: another of Steam's sounds. */
  sound?: boolean | number;
  /** False: only into Steam's list. */
  popup?: boolean;
  /** How long the pop-up stays, in milliseconds, from 1000 to 15000. */
  duration?: number;
}

type FrameySteamPress =
  | boolean
  | { readonly page: string }
  | { readonly call: string; readonly arg?: unknown }
  | {
      readonly place: string;
      readonly appId?: number;
      readonly page?: string;
      readonly id?: string;
      readonly text?: string;
    };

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

type FrameyNotifyAction = { id: string; label: string };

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
  method?: "GET" | "HEAD" | "POST" | "PUT" | "PATCH" | "DELETE";
  headers?: Record<string, string>;
  body?: string;
  /** A file or bytes as base64, instead of `body`. */
  body_b64?: string;
  max_bytes?: number;
  timeout?: number;
}

interface FrameyStreamOptions {
  method?: FrameyFetchOptions["method"];
  headers?: HeadersInit;
  /** Of any size. Text, a file, bytes or a form. */
  body?: BodyInit | null;
  /** Seconds until the answer begins, 1 to 60. After that only 30 seconds of silence end it. */
  timeout?: number;
  signal?: AbortSignal;
}

interface FrameyDownloadOptions {
  /** The file's name in your data folder. */
  to: string;
  method?: FrameyFetchOptions["method"];
  headers?: Record<string, string>;
  body?: string;
  /** The expected fingerprint. A file with another one never appears. */
  sha256?: string;
  onprogress?(news: FrameyDownloadNews): void;
}

interface FrameyDownloadNews {
  /** `waiting`: for its turn, or for the connection to come back. `asking`: the person is asked, because the file is over 2 GB. */
  state: "waiting" | "running" | "asking" | "done";
  bytes: number;
  total: number | null;
  /** From 0 to 1, or null while the size is not known. */
  part: number | null;
}

interface FrameyDownload extends Promise<{ root: "data"; path: string; bytes: number }> {
  /** With `true`, what has arrived stays, and the same download goes on there later. */
  stop(keep?: boolean): Promise<{ ok: true }>;
}

/** A function of your Python that runs. It settles with what that gives back, or rejects with an Error that has a `code`. */
interface FrameyJob<T = unknown> extends Promise<T> {
  readonly name: string;
  readonly now: FrameyJobNews | null;
  /** Hears how far it is, at once and at most four times a second. `part` is from 0 to 1. */
  progress(fn: (now: FrameyJobNews) => void): FrameyJob<T>;
  stop(): Promise<void>;
}
type FrameyJobNews = {
  state: "waiting" | "running" | "stopping";
  part: number | null;
  text: string;
};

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
  icon?: FrameyUiIcon;
  primary?: boolean;
  css?: string;
}

interface FrameyUiToggleOptions {
  label: string;
  /** A line that explains it. */
  note?: string;
  icon?: FrameyUiIcon;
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
  note?: string;
  icon?: FrameyUiIcon;
  /** Places on the rail, with or without a name. A press goes there. */
  marks?: (number | { value: number; label?: string })[];
  /** The usual value. An arrow on the slider goes back to it. */
  reset?: number;
  /** The person can press the number and type another. */
  exact?: boolean;
}

type FrameyUiListId = string | number;
type FrameyUiListSelection = FrameyUiListId | FrameyUiListId[] | null;

type FrameyUiListItem = { id?: FrameyUiListId; label: string; sub?: string; disabled?: boolean };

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
  note: string;
}

interface FrameyUiSlider extends FrameyUiControl {
  value: number;
  note: string;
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

interface FrameyUiMenuItem {
  id: FrameyUiListId;
  label?: string;
  sub?: string;
  disabled?: boolean;
  /** Red words, for what cannot be undone. */
  danger?: boolean;
  /** More things, which this one opens. */
  items?: (string | number | FrameyUiMenuItem)[];
}

type FrameyUiMenuOptions = { title?: string; items: Array<string | number | FrameyUiMenuItem> };

type FrameyUiCheckOptions = FrameyUiToggleOptions;

type FrameyUiValue = HTMLDivElement & { label: string; value: string | number | null };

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
  row(options: FrameyUiRowOptions): FrameyUiRow;
  /** A titled part of a page. A fault in it stays in it. */
  part(options: FrameyUiPartOptions): FrameyUiPart;
  picture(options: FrameyUiPictureOptions): FrameyUiPicture;
  pictures(options: FrameyUiPicturesOptions): FrameyUiPictures;
  scroll(options: FrameyUiScrollOptions): HTMLDivElement & FrameyUiScrollOptions;
  /** One line. It moves when it is too long and somebody points at it. */
  ticker(options: { label: string }): HTMLDivElement & { label: string };
  hints(options: { items: FrameyUiHint[] }): HTMLDivElement & { items: FrameyUiHint[] };
  /** A screen on top of the page. What `close(value)` was given, or null. */
  screen<T = unknown>(options: {
    title: string;
    render: (box: HTMLDivElement, close: (value?: T) => void) => void | Promise<void>;
  }): Promise<T | null>;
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

type FrameyMountHandle = { el: HTMLDivElement; unmount(): void };

interface FrameyGlobalZones {
  mount(id: string, options: FrameyMountOptions): FrameyResult<FrameyMountHandle>;
}

type FrameyTargetSuccess = { ok: true };

interface FrameyTarget {
  css(key: string, text: string): Promise<FrameyResult<FrameyTargetSuccess>>;
  js(key: string, code: string, teardown?: string): Promise<FrameyResult<FrameyTargetSuccess>>;
  remove(key?: string): Promise<FrameyResult<FrameyTargetSuccess>>;
}

type FrameyPickOptions = { root?: string; path?: string; exts?: string[]; title?: string };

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
type FrameyRead = { text?: string; b64?: string; bytes: number; size: number; truncated: boolean };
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
  readonly headset: FrameyHeadset;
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
  /** Runs a function of your backend.py, for as long as it takes, also while this page is closed. `jobs` finds those. */
  run<T = unknown>(name: string, ...args: unknown[]): FrameyJob<T>;
  jobs(): Promise<FrameyJob[]>;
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
  /** Like `fetch`, but for up to 128 MB (text and JSON 32 MB), as the browser's own Response: `text()`, `json()`, `blob()` or `body`. */
  stream(url: string, options?: FrameyStreamOptions): Promise<Response>;
  /** Saves a file of any size in your data folder. It goes on while Framey is closed. */
  download(url: string, options: FrameyDownloadOptions): FrameyDownload;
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

/** Steam's windows on the headset. A name that is not here may be one of Steam's own for a window that is new. */
type FrameySteamWindow =
  | "main"
  | "bar"
  | "side-menu"
  | "main-menu"
  | "menu"
  | "keyboard"
  | "notifications"
  | "volume"
  | "controllers"
  | "tooltip"
  | "footer"
  | "game"
  | "shared"
  | (string & {});

/** What a style or code in one of Steam's windows answers. It never throws. */
interface FrameyInWindow<T = unknown> {
  readonly ok: boolean;
  /** False: Steam has not opened this window now. The style or the code comes when it does. */
  readonly open?: boolean;
  readonly value?: T | null;
  readonly code?:
    | "no_window"
    | "asked"
    | "not_allowed"
    | "not_now"
    | "failed"
    | "bad_code"
    | "bad_style"
    | "too_large"
    | "too_many"
    | (string & {});
  readonly error?: string;
  /** Takes the style out, or calls the way back that the code gave. */
  remove(): void;
}

/** Any of Steam's windows, from the plugin's file inside Steam. */
interface FrameySteamWindows {
  windows(): Promise<{ name: FrameySteamWindow; open: boolean }[]>;
  style(window: FrameySteamWindow, css: string): Promise<FrameyInWindow<never>>;
  /** Needs a yes of its own. If the code gives back a function, Framey calls it when the plugin goes. */
  run<T = unknown, Given extends unknown[] = unknown[]>(
    window: FrameySteamWindow,
    code: string | ((...given: Given) => T | PromiseLike<T>),
    ...given: Given
  ): Promise<FrameyInWindow<T>>;
}

/** The part of the api that is there in Steam's page too. */
interface FrameyInsideSteamApi extends Pick<
  FrameyApi,
  "fetch" | "stream" | "openURL" | "run" | "jobs"
> {
  readonly id: string;
  call<T = unknown>(method: string, arg?: unknown): Promise<FrameyResult<T>>;
  readonly events: { on<T = unknown>(name: string, fn: (payload: T) => void): FrameyUnsubscribe };
  readonly steam: Pick<FrameySteam, "notify" | "open" | "downloads" | "games"> & FrameySteamWindows;
  readonly headset: FrameyHeadset;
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
