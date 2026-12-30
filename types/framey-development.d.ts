interface FrameyBarControls {
  readonly button: HTMLDivElement | null;
  set(on: unknown): void;
  dispose(): void;
  badge?: (count: unknown) => void;
  say?: (words: string) => void;
  news?: (words: unknown) => void;
}

interface Window {
  FYBar?: FrameyBarControls;
  FY_SAID?: Record<string, string>;
}
