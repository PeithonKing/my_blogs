// Renders one part of corexy.scad to STL with OpenSCAD compiled to WebAssembly.
// A fresh OpenSCAD instance per job (an instance can only run main() once).
import { createOpenSCAD } from './openscad_wasm.js';

self.onmessage = async (e) => {
	const { id, scad, part, defs } = e.data;
	const log = [];
	try {
		const o = await createOpenSCAD({ noInitialRun: true, print: (s) => log.push(s), printErr: (s) => log.push(s) });
		const inst = o.getInstance();
		inst.FS.writeFile('/corexy.scad', scad);
		const args = ['/corexy.scad', '-D', `part="${part}"`];
		for (const [k, v] of Object.entries(defs)) args.push('-D', `${k}=${v}`);
		args.push('-o', '/out.stl');
		try { inst.callMain(args); } catch (err) { log.push(String(err && err.message || err)); }
		let bytes = null;
		try { bytes = inst.FS.readFile('/out.stl'); } catch (err) { /* failed: no output */ }
		const problems = log.filter((l) => /ERROR|Assertion|assert/i.test(l));
		self.postMessage({ id, part, bytes, problems }, bytes ? [bytes.buffer] : []);
	} catch (err) {
		self.postMessage({ id, part, bytes: null, problems: [String(err && err.message || err)] });
	}
};
