// One verdict on the fleet's TypeScript glue: for each file named, Deno's formatter, linter and
// type checker (with the strict options of the deno.json beside this script), then, where the
// machine has it, the type-aware linter of the work repositories (oxlint with oxlint-tsgolint)
// for the mistakes Deno's own linter cannot see: a promise nobody awaits, an await on a plain
// value, a promise used where a plain value is expected.
//
// Its rule list is the generic part of the work repositories' own list (their React, test and
// project rules have no place in glue). The stricter "unsafe value" rules are left out on purpose: it cannot follow
// Deno's library imports (`jsr:…`), so every use of a library would be reported.
//
// Usage: deno run -q --no-prompt --allow-run=deno,oxlint --allow-read
//          --allow-env=PATH,HOME,TMPDIR --allow-write=/var/tmp,/dupka ts_check.ts FILE…
// Its working copies go into a fresh folder under $TMPDIR when this run may write there, else
// under /var/tmp; the folder is removed at the end.
// Exit 0: every check passed. Exit 1: the lines above say which check failed on which file.

const here = new URL(".", import.meta.url).pathname;
const files = Deno.args;
if (files.length === 0) {
  console.error("usage: ts_check.ts FILE…");
  Deno.exit(1);
}

// Each program gets a small environment of its own. Deno starts no program whose environment
// holds LD_LIBRARY_PATH, and on a workstation mise puts that variable into every tool it starts.
const ENV = { PATH: Deno.env.get("PATH") ?? "", HOME: Deno.env.get("HOME") ?? "", NO_COLOR: "1" };

async function step(name: string, prog: string, args: string[]): Promise<boolean> {
  let out;
  try {
    out = await new Deno.Command(prog, { args, stdout: "piped", stderr: "piped", clearEnv: true, env: ENV }).output();
  } catch (e) {
    if (e instanceof Deno.errors.NotFound) {
      console.log(`skipped  ${name}: ${prog} is not on this machine`);
      return true;
    }
    throw e;
  }
  const text = (new TextDecoder().decode(out.stdout) + new TextDecoder().decode(out.stderr)).trim();
  console.log(`${out.success ? "ok      " : "FAILED  "} ${name}`);
  if (!out.success) console.log(text.split("\n").slice(0, 40).join("\n"));
  return out.success;
}

const config = `${here}deno.json`;
let good = true;
good = await step("format", "deno", ["fmt", "--check", "--config", config, ...files]) && good;
good = await step("lint", "deno", ["lint", "--config", config, ...files]) && good;
good = await step("types", "deno", ["check", "--config", config, ...files]) && good;

// A Mac sets TMPDIR to a folder of its own under /var/folders, which the run line above does not
// open for writing: the folder named there is taken only when this run may write to it.
async function workingFolder(): Promise<string> {
  const wanted = Deno.env.get("TMPDIR");
  if (wanted !== undefined) {
    const write = await Deno.permissions.query({ name: "write", path: wanted });
    if (write.state === "granted") return wanted;
  }
  return "/var/tmp";
}

const tmp = await Deno.makeTempDir({ dir: await workingFolder(), prefix: "ts_check_" });
try {
  const types = await new Deno.Command("deno", {
    args: ["types"],
    stdout: "piped",
    stderr: "null",
    clearEnv: true,
    env: ENV,
  }).output();
  await Deno.writeFile(`${tmp}/deno.d.ts`, types.stdout);
  for (const f of files) await Deno.copyFile(f, `${tmp}/${f.split("/").at(-1) ?? "file.ts"}`);
  await Deno.writeTextFile(
    `${tmp}/tsconfig.json`,
    JSON.stringify({
      compilerOptions: {
        strict: true,
        target: "esnext",
        module: "esnext",
        moduleResolution: "bundler",
        allowImportingTsExtensions: true,
        noEmit: true,
        skipLibCheck: true,
        lib: ["esnext"],
      },
      include: ["*.ts"],
    }),
  );
  await Deno.writeTextFile(
    `${tmp}/.oxlintrc.json`,
    JSON.stringify({
      plugins: ["typescript", "oxc"],
      categories: { correctness: "error" },
      rules: {
        "typescript/no-floating-promises": "error",
        "typescript/no-misused-promises": "error",
        "typescript/await-thenable": "error",
        "typescript/switch-exhaustiveness-check": "error",
        "typescript/only-throw-error": "error",
        "typescript/no-base-to-string": "error",
        "typescript/no-deprecated": "error",
        "typescript/no-unnecessary-type-assertion": "error",
        "typescript/no-explicit-any": "error",
        "typescript/no-non-null-assertion": "error",
        "oxc/no-accumulating-spread": "error",
        "eqeqeq": "error",
        "radix": "error",
        "max-depth": "error",
      },
    }),
  );
  const names = files.map((f) => `${tmp}/${f.split("/").at(-1) ?? "file.ts"}`);
  good = await step("promises", "oxlint", [
    "--type-aware",
    "-c",
    `${tmp}/.oxlintrc.json`,
    "--tsconfig",
    `${tmp}/tsconfig.json`,
    ...names,
  ]) && good;
} finally {
  await Deno.remove(tmp, { recursive: true });
}
Deno.exit(good ? 0 : 1);
