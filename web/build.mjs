import {build} from "esbuild";
import {copyFileSync, mkdirSync} from "node:fs";

mkdirSync("static", {recursive:true});
for (const file of ["student.webp", "pencil.webp", "book.svg"])
  copyFileSync("assets/" + file, "static/" + file);
for (const family of ["newsreader", "source-sans-3"]) {
  const root = "node_modules/@fontsource-variable/" + family;
  copyFileSync(root + "/LICENSE", "static/" + family + "-license.txt");
  for (const style of family === "newsreader" ? ["normal","italic"] : ["normal"]) {
    copyFileSync(root + "/files/" + family + "-latin-wght-" + style + ".woff2",
      "static/" + family + (style === "italic" ? "-italic" : "") + ".woff2");
  }
}
await build({
  entryPoints:["src/App.jsx"], outfile:"static/app.js", bundle:true,
  minify:true, jsx:"automatic", target:"es2020", legalComments:"linked",
  define:{"process.env.NODE_ENV":'"production"'}
});
