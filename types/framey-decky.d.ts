/** What Framey's own page for Decky's store gets from the service. A plugin does not need these. */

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
  /** Programs for PC processors that the headset translates, by their place in the package. */
  translated: string[];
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
