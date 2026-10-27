/**
 * iOS over USB: push files into an iPhone/iPad app's Documents container.
 *
 * Why this exists
 * ---------------
 * Getting a config file (e.g. an OpenVPN `.ovpn` with an embedded private key and
 * a `<tls-crypt>` static key) onto an iPhone the obvious way means serving it over
 * HTTP and downloading it in Safari. That exposes the key material in plaintext on
 * the local network. This extension instead uses the physical USB cable.
 *
 * How it works
 * ------------
 * No extra tooling is required. `usbmuxd` + `gvfs-backends` are normally installed
 * on a Debian desktop, and GVFS's AFC backend (`gvfsd-afc`) has Apple's
 * `house_arrest` protocol compiled in. That gives two distinct mount points:
 *
 *   afc://<UDID>/      -> /var/mobile/Media (DCIM, Downloads, ...)
 *                         Writable, but NOT reachable from the Files app.
 *
 *   afc://<UDID>:<n>/  -> app containers (house_arrest)
 *                         Writable, and the app's Documents folder is what shows
 *                         up in Files app under "On My iPhone > <App>".
 *
 * The app-container URI is discovered from `gio mount -li` rather than hardcoding
 * the port, because the volume monitor assigns it.
 *
 * Footgun this extension guards against
 * ------------------------------------
 * `gio list` on a URI it cannot resolve SILENTLY falls back to the process working
 * directory. During development that made `gio list -a "afc://.../net.openvpn.connect.app/"`
 * print the local repo. Every read here is therefore gated by `assertAfcUri()`,
 * which rejects any location whose `gio info` does not report `id::filesystem: afc:`.
 *
 * Mount lifecycle
 * ---------------
 * Mounts are made lazily per operation and are NOT released after each tool call,
 * because the next call would just remount them. Only mounts this runtime actually
 * created are released, on `session_shutdown`; a volume the desktop's volume monitor
 * already mounted is left alone. These volumes carry `should_automount=1`, so the
 * desktop usually mounts first and teardown is typically a no-op.
 *
 * Safety rules
 * ------------
 * - Never echo file contents; only paths, sizes, and digests.
 * - No shell: all commands run via execFile/spawn with argv arrays.
 * - Refuse to clobber an existing remote file unless `overwrite` is set.
 * - Refuse to delete directories, and verify deletion rather than trusting exit codes.
 */

import { execFile, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { createReadStream, statSync } from "node:fs";
import { readdir } from "node:fs/promises";
import { basename } from "node:path";
import { promisify } from "node:util";

import { Type } from "@earendil-works/pi-ai";
import { defineTool, type ExtensionAPI } from "@earendil-works/pi-coding-agent";

const execFileAsync = promisify(execFile);

const GIO = "gio";
const LOCKDOWN_DIR = "/var/lib/lockdown";
const DEFAULT_TIMEOUT_MS = 60_000;
const COPY_TIMEOUT_MS = 300_000;

/** Expected, human-actionable failure. */
class IosUsbError extends Error {}

interface GioResult {
	stdout: string;
	stderr: string;
	code: number;
}

async function gio(args: string[], timeout = DEFAULT_TIMEOUT_MS): Promise<GioResult> {
	try {
		const { stdout, stderr } = await execFileAsync(GIO, args, {
			timeout,
			maxBuffer: 16 * 1024 * 1024,
			encoding: "utf8",
		});
		return { stdout, stderr, code: 0 };
	} catch (error) {
		const e = error as {
			stdout?: string;
			stderr?: string;
			code?: number | string;
			killed?: boolean;
			message?: string;
		};
		if (e.code === "ENOENT") {
			throw new IosUsbError(`\`${GIO}\` is not installed. Install glib2/gvfs (gio) to use this extension.`);
		}
		if (e.killed) {
			throw new IosUsbError(`\`gio ${args.join(" ")}\` timed out after ${timeout}ms.`);
		}
		return {
			stdout: e.stdout ?? "",
			stderr: e.stderr ?? e.message ?? String(error),
			code: typeof e.code === "number" ? e.code : 1,
		};
	}
}

interface Device {
	udid: string;
	/** App-container (house_arrest) URI, always ends with "/". */
	uri: string;
}

/**
 * Discover iOS app-container mounts. The UDID is derived from the URI itself so
 * we never have to pair `uuid=` lines with `activation_root=` lines.
 */
async function findDevices(): Promise<Device[]> {
	const { stdout, code, stderr } = await gio(["mount", "-li"]);
	if (code !== 0) {
		throw new IosUsbError(`\`gio mount -li\` failed: ${stderr.trim() || `exit ${code}`}`);
	}

	const devices = new Map<string, Device>();
	const re = /activation_root=(afc:\/\/([0-9A-Za-z-]+):(\d+)\/?)/g;
	for (const match of stdout.matchAll(re)) {
		const rawUri = match[1];
		const udid = match[2];
		if (!udid || !rawUri) continue;
		const uri = rawUri.endsWith("/") ? rawUri : `${rawUri}/`;
		if (!devices.has(udid)) devices.set(udid, { udid, uri });
	}
	return [...devices.values()];
}

/** Best-effort context for when no device is exposed. */
async function deviceDiagnostics(): Promise<string> {
	const lines: string[] = [];

	try {
		const { stdout } = await execFileAsync("lsusb", [], { encoding: "utf8", timeout: 10_000 });
		const apple = stdout.split("\n").filter((line) => /05ac:12a8|Apple Inc\./i.test(line));
		lines.push(
			apple.length > 0
				? `USB: device present -> ${apple.map((l) => l.trim()).join("; ")}`
				: "USB: no Apple iOS device visible (cable connected and phone unlocked?)",
		);
	} catch {
		lines.push("USB: could not run lsusb");
	}

	try {
		const entries = await readdir(LOCKDOWN_DIR);
		const udids = entries
			.filter((entry) => entry.endsWith(".plist") && entry !== "SystemConfiguration.plist")
			.map((entry) => entry.replace(/\.plist$/, ""));
		lines.push(
			udids.length > 0
				? `pairing records: ${udids.join(", ")}`
				: "pairing records: none (the phone needs to be trusted at least once)",
		);
	} catch {
		lines.push(`pairing records: cannot read ${LOCKDOWN_DIR} (is this user in the plugdev group?)`);
	}

	return lines.map((line) => `  ${line}`).join("\n");
}

async function resolveDevice(device?: string): Promise<Device> {
	const devices = await findDevices();

	if (devices.length === 0) {
		throw new IosUsbError(
			`No iOS app-container volume is exposed over USB.\n${await deviceDiagnostics()}\n\n` +
				"Fix: connect the phone by cable, unlock it, and tap \"Trust This Computer\" if prompted.",
		);
	}

	if (device) {
		const normalize = (value: string) => value.replace(/-/g, "").toLowerCase();
		const match = devices.find(
			(candidate) =>
				normalize(candidate.udid) === normalize(device) ||
				normalize(candidate.udid).endsWith(normalize(device)),
		);
		if (!match) {
			throw new IosUsbError(
				`Device "${device}" not found. Connected: ${devices.map((d) => d.udid).join(", ")}`,
			);
		}
		return match;
	}

	if (devices.length > 1) {
		throw new IosUsbError(
			`Multiple iOS devices are connected (${devices.map((d) => d.udid).join(", ")}). ` +
				"Pass `device` to choose one.",
		);
	}

	const [only] = devices;
	if (!only) throw new IosUsbError("No iOS device found.");
	return only;
}

/**
 * URIs this runtime actually mounted. A volume the desktop's volume monitor already
 * mounted is deliberately NOT tracked, so teardown never yanks a mount out from
 * under the file manager. These volumes carry `should_automount=1`, so in practice
 * the desktop usually mounts first and this set stays empty.
 */
const mountsMade = new Set<string>();

async function ensureMounted(uri: string): Promise<void> {
	const { code, stderr } = await gio(["mount", uri]);
	const message = stderr.trim();
	// A device that is already mounted yields exit 2 with "Location is already mounted".
	if (/already mounted/i.test(message)) return;
	if (code === 0) {
		mountsMade.add(uri);
		return;
	}
	throw new IosUsbError(
		`Could not mount ${uri}: ${message || `exit ${code}`}\n` +
			"The phone is probably locked. Unlock it and unlock the app container, then retry.",
	);
}

/** Release only mounts this runtime created. Never throws: safe to call at shutdown. */
async function releaseMounts(): Promise<string[]> {
	const released: string[] = [];
	for (const uri of [...mountsMade]) {
		mountsMade.delete(uri);
		const { code, stderr } = await gio(["mount", "-u", uri], 30_000);
		// Already released by the user or the volume monitor is not a failure.
		if (code === 0 || /not mounted|no such/i.test(stderr)) released.push(uri);
	}
	return released;
}

/**
 * Guard against `gio` transparently falling back to a local path.
 * `gio info` on a real AFC location reports `id::filesystem: afc:host=<udid>,port=<n>`.
 */
async function assertAfcUri(uri: string): Promise<void> {
	const { stdout, code, stderr } = await gio(["info", uri]);
	if (code !== 0) {
		throw new IosUsbError(`Cannot inspect ${uri}: ${stderr.trim() || `exit ${code}`}`);
	}
	if (!/^\s*id::filesystem:\s*afc:/m.test(stdout)) {
		throw new IosUsbError(
			`Refusing to operate on ${uri}: gio does not report an AFC (iOS over USB) filesystem for it. ` +
				"This is the guard against gio silently resolving an unmounted URI to a local directory.",
		);
	}
}

async function listNames(uri: string): Promise<string[]> {
	await assertAfcUri(uri);
	const { stdout, code, stderr } = await gio(["list", uri]);
	if (code !== 0) {
		throw new IosUsbError(`Cannot list ${uri}: ${stderr.trim() || `exit ${code}`}`);
	}
	return stdout
		.split("\n")
		.map((line) => line.trim())
		.filter(Boolean);
}

function requireSafeSegment(value: string, field: string): string {
	if (!value || value === "." || value === "..") {
		throw new IosUsbError(`\`${field}\` must be a non-empty name (got ${JSON.stringify(value)}).`);
	}
	const hasControlChar = Array.from(value).some((char) => {
		const code = char.codePointAt(0);
		return code !== undefined && code < 0x20;
	});
	if (value.includes("/") || value.includes("\\") || hasControlChar) {
		throw new IosUsbError(`\`${field}\` must not contain path separators or control characters: ${value}`);
	}
	if (/[#?%]/.test(value)) {
		throw new IosUsbError(
			`\`${field}\` must not contain URI-special characters (#, ?, %): ${value}`,
		);
	}
	return value;
}

function joinUri(base: string, segment: string): string {
	const root = base.endsWith("/") ? base : `${base}/`;
	return `${root}${segment}`;
}

function sha256Local(path: string): Promise<string> {
	return new Promise((resolve, reject) => {
		const hash = createHash("sha256");
		const stream = createReadStream(path);
		stream.on("data", (chunk) => hash.update(chunk));
		stream.on("error", reject);
		stream.on("end", () => resolve(hash.digest("hex")));
	});
}

/** Stream the remote file through `gio cat` into a digest; never buffer it in memory. */
function sha256Remote(uri: string): Promise<string> {
	return new Promise((resolve, reject) => {
		const hash = createHash("sha256");
		const child = spawn(GIO, ["cat", uri], { stdio: ["ignore", "pipe", "pipe"] });
		let stderr = "";

		child.stdout.on("data", (chunk: Buffer) => hash.update(chunk));
		child.stderr.on("data", (chunk: Buffer) => {
			stderr += chunk.toString();
		});
		child.on("error", (error) => {
			reject(
				(error as NodeJS.ErrnoException).code === "ENOENT"
					? new IosUsbError(`\`${GIO}\` is not installed.`)
					: error,
			);
		});
		child.on("close", (code) => {
			if (code !== 0) {
				reject(new IosUsbError(`Reading ${uri} failed (exit ${code}): ${stderr.trim()}`));
				return;
			}
			resolve(hash.digest("hex"));
		});
	});
}

async function remoteStat(uri: string): Promise<{ size?: number; type?: number }> {
	const { stdout, code } = await gio(["info", uri]);
	if (code !== 0) return {};
	const size = stdout.match(/^\s*standard::size:\s*(\d+)/m);
	// standard::type: 1 = regular file, 2 = directory
	const type = stdout.match(/^\s*standard::type:\s*(\d+)/m);
	return {
		size: size ? Number(size[1]) : undefined,
		type: type ? Number(type[1]) : undefined,
	};
}

/** Resolve device + app (+ optional subdirectory) to a verified AFC directory URI. */
async function resolveAppUri(device: string | undefined, app: string, subpath?: string) {
	const target = await resolveDevice(device);
	await ensureMounted(target.uri);

	let uri = joinUri(target.uri, requireSafeSegment(app, "app"));
	if (subpath) {
		for (const segment of subpath.split("/").filter(Boolean)) {
			uri = joinUri(uri, requireSafeSegment(segment, "path"));
		}
	}
	await assertAfcUri(uri);
	return { target, uri };
}

const listAppsTool = defineTool({
	name: "ios_list_apps",
	label: "List iOS App Containers",
	description:
		"List the app bundle IDs whose Documents folders are reachable over USB from a connected iPhone/iPad " +
		"(Apple house_arrest via gvfs). Use this first to find the target `app` for ios_push_file. " +
		"Requires the device to be cabled, unlocked, and trusted.",
	parameters: Type.Object({
		device: Type.Optional(
			Type.String({ description: "Device UDID. Omit when exactly one iOS device is connected." }),
		),
	}),
	annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false },
	async execute(_toolCallId, params) {
		const target = await resolveDevice(params.device);
		await ensureMounted(target.uri);
		const apps = await listNames(target.uri);

		const text =
			apps.length === 0
				? `Device ${target.udid}: no app containers are exposed (no installed app declares document sharing).`
				: `Device ${target.udid} exposes ${apps.length} app container(s):\n${apps
						.map((app) => `  ${app}`)
						.join("\n")}\n\nMount: ${target.uri}`;

		return {
			content: [{ type: "text" as const, text }],
			details: { udid: target.udid, mountUri: target.uri, apps },
		};
	},
});

const listAppFilesTool = defineTool({
	name: "ios_list_app_files",
	label: "List Files in iOS App Container",
	description:
		"List the files inside an iOS app's Documents folder over USB. Use it to confirm what a previous " +
		"ios_push_file left behind, or to pick a path. Never returns file contents.",
	parameters: Type.Object({
		app: Type.String({ description: "App bundle ID, e.g. net.openvpn.connect.app." }),
		device: Type.Optional(
			Type.String({ description: "Device UDID. Omit when exactly one iOS device is connected." }),
		),
		path: Type.Optional(
			Type.String({ description: "Optional subdirectory inside the app container, e.g. mmkv." }),
		),
	}),
	annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false },
	async execute(_toolCallId, params) {
		const { target, uri } = await resolveAppUri(params.device, params.app, params.path);
		const entries = await listNames(uri);
		const text =
			entries.length === 0
				? `${uri} is empty.`
				: `${uri} contains ${entries.length} entr${entries.length === 1 ? "y" : "ies"}:\n${entries
						.map((entry) => `  ${entry}`)
						.join("\n")}`;

		return {
			content: [{ type: "text" as const, text }],
			details: { udid: target.udid, uri, entries },
		};
	},
});

const pushFileTool = defineTool({
	name: "ios_push_file",
	label: "Push File to iOS App",
	description:
		"Copy a local file into an iOS app's Documents container over the USB cable (gvfs house_arrest), " +
		"then verify it byte-for-byte with SHA-256. This keeps sensitive payloads such as VPN profiles " +
		"(which embed private keys and tls-crypt static keys) off the network entirely — prefer it over " +
		"serving files over HTTP for Safari. The file lands where the Files app shows it under " +
		"'On My iPhone > <App>', so an app like OpenVPN Connect (net.openvpn.connect.app) can import it. " +
		"Requires the device to be cabled, unlocked, and trusted.",
	parameters: Type.Object({
		source: Type.String({ description: "Local path of the file to upload." }),
		app: Type.String({ description: "Target app bundle ID, e.g. net.openvpn.connect.app." }),
		device: Type.Optional(
			Type.String({ description: "Device UDID. Omit when exactly one iOS device is connected." }),
		),
		name: Type.Optional(
			Type.String({ description: "Remote filename. Defaults to the basename of `source`." }),
		),
		overwrite: Type.Optional(
			Type.Boolean({ description: "Replace an existing remote file of the same name. Default false." }),
		),
		verify: Type.Optional(
			Type.Boolean({ description: "Compare SHA-256 of local and remote file. Default true." }),
		),
	}),
	annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: false },
	async execute(_toolCallId, params) {
		const app = requireSafeSegment(params.app, "app");
		const remoteName = requireSafeSegment(params.name ?? basename(params.source), "name");
		const overwrite = params.overwrite ?? false;
		const verify = params.verify ?? true;

		// 1. Validate the local file without reading its contents.
		let size: number;
		try {
			const stat = statSync(params.source);
			if (!stat.isFile()) throw new IosUsbError(`Not a regular file: ${params.source}`);
			size = stat.size;
		} catch (error) {
			if (error instanceof IosUsbError) throw error;
			throw new IosUsbError(`Local file not found or unreadable: ${params.source}`);
		}

		// 2. Resolve the device and the target app container.
		const { target, uri: appUri } = await resolveAppUri(params.device, app);
		const destUri = joinUri(appUri, remoteName);

		// 3. Refuse to clobber unless asked.
		const existing = await listNames(appUri);
		const alreadyThere = existing.includes(remoteName);
		if (alreadyThere && !overwrite) {
			throw new IosUsbError(
				`${destUri} already exists (${(await remoteStat(destUri)).size ?? "?"} bytes). ` +
					"Re-run with `overwrite: true` to replace it.",
			);
		}

		// 4. Copy.
		const copy = await gio(["copy", params.source, destUri], COPY_TIMEOUT_MS);
		if (copy.code !== 0) {
			throw new IosUsbError(
				`Copy failed: ${copy.stderr.trim() || `exit ${copy.code}`}\n` +
					"If the phone is locked, unlock it and retry.",
			);
		}

		// 5. Confirm it landed in the app container, not somewhere else.
		const after = await listNames(appUri);
		if (!after.includes(remoteName)) {
			throw new IosUsbError(
				`Copy reported success but ${remoteName} is not listed in ${appUri}. Nothing was verified.`,
			);
		}

		const { size: remote } = await remoteStat(destUri);
		if (remote !== undefined && remote !== size) {
			throw new IosUsbError(
				`Size mismatch after copy: local ${size} bytes, remote ${remote} bytes (${destUri}).`,
			);
		}

		// 6. Byte-for-byte verification.
		let localDigest: string | undefined;
		let remoteDigest: string | undefined;
		if (verify) {
			localDigest = await sha256Local(params.source);
			remoteDigest = await sha256Remote(destUri);
			if (localDigest !== remoteDigest) {
				throw new IosUsbError(
					`Checksum mismatch for ${destUri}.\n  local:  ${localDigest}\n  remote: ${remoteDigest}`,
				);
			}
		}

		const lines = [
			`Copied ${params.source} -> ${destUri}`,
			`  device:  ${target.udid}`,
			`  size:    ${size} bytes`,
			alreadyThere ? "  replaced an existing file (overwrite: true)" : "  new file",
			verify ? `  sha256:  ${localDigest} (verified match)` : "  sha256:  not verified (verify: false)",
			"",
			"The file now sits in the app's Documents folder, visible in the Files app under",
			"\"On My iPhone > <App>\". Import it in the app, then delete the copy so the",
			"payload does not linger in a shareable location.",
		];

		return {
			content: [{ type: "text" as const, text: lines.join("\n") }],
			details: {
				udid: target.udid,
				app,
				source: params.source,
				remoteUri: destUri,
				size,
				replaced: alreadyThere,
				verified: verify,
				sha256: localDigest,
			},
		};
	},
});

const removeFileTool = defineTool({
	name: "ios_remove_file",
	label: "Remove File from iOS App",
	description:
		"Delete a single file from an iOS app's Documents container over USB. Use it to clean up after an app " +
		"has imported an uploaded payload — e.g. removing a VPN profile left behind by ios_push_file so its " +
		"private key and tls-crypt static key do not linger in a Files-app-reachable location. " +
		"Deletes exactly one named regular file; directories are refused. " +
		"Requires the device to be cabled, unlocked, and trusted.",
	parameters: Type.Object({
		app: Type.String({ description: "App bundle ID, e.g. net.openvpn.connect.app." }),
		name: Type.String({ description: "Exact filename to delete (no path separators)." }),
		device: Type.Optional(
			Type.String({ description: "Device UDID. Omit when exactly one iOS device is connected." }),
		),
		path: Type.Optional(
			Type.String({ description: "Optional subdirectory inside the app container, e.g. mmkv." }),
		),
		missingOk: Type.Optional(
			Type.Boolean({ description: "Succeed quietly if the file is already gone. Default false." }),
		),
	}),
	annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: true, openWorldHint: false },
	async execute(_toolCallId, params) {
		const name = requireSafeSegment(params.name, "name");
		const { target, uri: dirUri } = await resolveAppUri(params.device, params.app, params.path);
		const fileUri = joinUri(dirUri, name);

		const before = await listNames(dirUri);
		if (!before.includes(name)) {
			if (params.missingOk) {
				return {
					content: [{ type: "text" as const, text: `${fileUri} is already absent; nothing to remove.` }],
					details: { udid: target.udid, remoteUri: fileUri, removed: false },
				};
			}
			throw new IosUsbError(`${fileUri} does not exist. Pass \`missingOk: true\` to treat that as success.`);
		}

		const stat = await remoteStat(fileUri);
		if (stat.type === 2) {
			throw new IosUsbError(
				`Refusing to remove ${fileUri}: it is a directory. Delete its contents explicitly instead.`,
			);
		}

		const removed = await gio(["remove", fileUri]);
		if (removed.code !== 0) {
			throw new IosUsbError(`Removal failed: ${removed.stderr.trim() || `exit ${removed.code}`}`);
		}

		// Confirm it is really gone rather than trusting the exit code.
		const after = await listNames(dirUri);
		if (after.includes(name)) {
			throw new IosUsbError(`gio reported success but ${name} is still listed in ${dirUri}.`);
		}

		const sizeNote = stat.size !== undefined ? `, ${stat.size} bytes` : "";
		const text = [
			`Removed ${fileUri}${sizeNote}`,
			`  device: ${target.udid}`,
			"",
			"The file is gone from the device. If it held credentials, confirm the app has already",
			"imported what it needs before relying on this removal.",
		].join("\n");

		return {
			content: [{ type: "text" as const, text }],
			details: {
				udid: target.udid,
				remoteUri: fileUri,
				removed: true,
				removedBytes: stat.size,
			},
		};
	},
});

export default function (pi: ExtensionAPI) {
	pi.registerTool(listAppsTool);
	pi.registerTool(listAppFilesTool);
	pi.registerTool(pushFileTool);
	pi.registerTool(removeFileTool);

	// Release only the mounts this runtime created; a mount owned by the desktop's
	// volume monitor is left untouched. Idempotent and never throws, as required of
	// session_shutdown handlers (quit, reload, and session replacement all land here).
	pi.on("session_shutdown", async () => {
		try {
			await releaseMounts();
		} catch {
			// A leftover mount is harmless; a throwing shutdown handler is not.
		}
	});
}
