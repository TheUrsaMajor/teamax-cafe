// Builds the website into dist/. Run: npm install && node build.js
const fs=require('fs'),path=require('path'),es=require('esbuild'),c=require('crypto');const R=__dirname,D=R+'/dist';
fs.rmSync(D,{recursive:true,force:true});fs.cpSync(R+'/site',D,{recursive:true});
fs.mkdirSync(D+'/fonts',{recursive:true});fs.copyFileSync(R+'/node_modules/@fontsource-variable/outfit/files/outfit-latin-wght-normal.woff2',D+'/fonts/outfit.woff2');fs.copyFileSync(R+'/node_modules/@fontsource/lilita-one/files/lilita-one-latin-400-normal.woff2',D+'/fonts/lilita.woff2');
const P=JSON.parse(fs.readFileSync(R+'/partials.json'));const V=[];
const h=s=>c.createHash('md5').update(s).digest('hex').slice(0,8);const map={};
for(const n of ['app','staff','admin']){if(!fs.existsSync(R+`/src/${n}.js`))continue;
 let o=es.buildSync({entryPoints:[R+`/src/${n}.js`],bundle:true,minify:true,target:'es2018',format:'iife',write:false}).outputFiles[0].text;if(n=='app')o='window.TM_MARK='+JSON.stringify(P.MARK)+';'+o;fs.writeFileSync(D+`/${n}.js`,o);map[`/${n}.js`]=h(o)}
const base=fs.readFileSync(R+'/src/base.css','utf8');for(const [o,s] of [['app','app'],['panel','panel']]){if(!fs.existsSync(R+`/src/${s}.css`))continue;const t=es.transformSync(base+fs.readFileSync(R+`/src/${s}.css`,'utf8'),{loader:'css',minify:true}).code;fs.writeFileSync(D+`/${o}.css`,t);map[`/${o}.css`]=h(t)}
const q=es.buildSync({stdin:{contents:"import * as m from 'qrcode-generator';window.qrcode=m.default||m",resolveDir:__dirname},bundle:true,minify:true,format:'iife',target:'es2018',write:false}).outputFiles[0].text;fs.writeFileSync(D+'/qr.js',q);
for(const f of fs.readdirSync(R+'/src').filter(f=>f.endsWith('.html'))){let t=fs.readFileSync(R+'/src/'+f,'utf8').replace('<!--LOGO-->',P.LOGO).replace(/<!--MARK-->/g,P.MARK);for(const k in map)t=t.split(`"${k}"`).join(`"${k}?v=${map[k]}"`);fs.writeFileSync(D+'/'+f,t)}
for(const f of fs.readdirSync(D))if(fs.statSync(D+'/'+f).isFile())console.log(f,fs.statSync(D+'/'+f).size);
