import { build } from 'esbuild'
import { readFile, writeFile, mkdir, copyFile, readdir } from 'node:fs/promises'
import { createHash } from 'node:crypto'
const target = '../vba2src_app/assets/note'
await mkdir(target, { recursive: true })
await build({ entryPoints: ['src/editor.js'], bundle: true, minify: true, target: 'chrome120', format: 'iife', outfile: `${target}/editor.js`, legalComments: 'eof' })
for (const file of ['index.html', 'editor.css']) await copyFile(`src/${file}`, `${target}/${file}`)
const licenses = []
async function collect(dir) {
  for (const name of await readdir(dir)) {
    if (name.startsWith('.')) continue
    const path = `${dir}/${name}`
    if (name.startsWith('@')) { await collect(path); continue }
    try {
      const pkg = JSON.parse(await readFile(`${path}/package.json`, 'utf8'))
      const licenseFile = (await readdir(path)).find(x => /^licen[sc]e(?:\.md|\.txt)?$/i.test(x))
      if (licenseFile) licenses.push(`${pkg.name} ${pkg.version}\n${await readFile(`${path}/${licenseFile}`, 'utf8')}`)
    } catch { /* platform-only optional build packages */ }
  }
}
await collect('node_modules')
await writeFile(`${target}/THIRD_PARTY_LICENSES.txt`, licenses.join('\n\n' + '='.repeat(72) + '\n\n'))
const sources = ['package.json', 'package-lock.json', 'build.mjs', ...(await readdir('src')).map(x => `src/${x}`)].sort()
const hashes = {}
for (const file of sources) hashes[file] = createHash('sha256').update((await readFile(file, 'utf8')).replace(/\r\n/g, '\n')).digest('hex')
await writeFile(`${target}/sources.json`, JSON.stringify(hashes, null, 2) + '\n')
