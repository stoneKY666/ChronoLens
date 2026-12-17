// Node.js 18+. All runtime resources are inlined. Only --cdn needs connectivity.
const fs=require('node:fs'),crypto=require('node:crypto'),child=require('node:child_process');
process.chdir(__dirname);
const read=file=>fs.readFileSync(file,'utf8');
const sha=buf=>crypto.createHash('sha256').update(buf).digest('hex');
const pins={
 'three.min.js':'3a6602548c758cca4e2762d50e802a5400b4c663b6a638d76a9163598467ded4',
 'OrbitControls.js':'fab106fa8f5eafb9d16216c9b454d673fc5d974be2c20a7a6f05cb6d4e66cee2'
};
async function pack(){
 child.execFileSync(process.execPath,['validate.cjs'],{stdio:'inherit'});
 const html=read('index.html');
 for(const [,file,url] of html.matchAll(/<script src="([^"]+)" data-cdn="([^"]+)"/g)){
  let buf;
  if(process.argv.includes('--cdn')){
   const res=await fetch(url);
   if(!res.ok)throw Error(url+' '+res.status);
   buf=Buffer.from(await res.arrayBuffer());
  }else buf=fs.readFileSync(file);
  if(sha(buf)!==pins[file])throw Error('Unexpected CDN asset '+file);
  if(process.argv.includes('--cdn'))fs.writeFileSync(file,buf)
 }
 const types={'narration.mp3':'audio/mpeg','terrain.webp':'image/webp','portraits.png':'image/png'},assets={};
 for(const [key,mime] of Object.entries(types))assets[key]=[mime,fs.readFileSync(key).toString('base64')];
 fs.writeFileSync('surface.js',"const SURFACE_URI='data:image/webp;base64,"+assets['terrain.webp'][1]+"';\n");
 const css=read('style.css').replace('background:url(portraits.png);','');
 const result=html.replace('<link rel="stylesheet" href="style.css">',()=>'<style>'+css+'</style>')
  .replace(/<script src="([^"]+)"([^>]*)><\/script>/g,(_,file,attrs)=>{
    let script=read(file);
    if(file==='surface.js')script='const packed=Object.fromEntries(Object.entries('+JSON.stringify(assets)+').map(([key,[type,data]])=>[key,URL.createObjectURL(new Blob([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],{type}))]));\nconst SURFACE_URI=packed["terrain.webp"];';
    if(file==='app.js')script=script.replace('renderLesson(DEMO_LESSON_SCHEMA);','renderLesson(DEMO_LESSON_SCHEMA,packed);');
    if(file==='three.min.js')script='/*'+read('three-LICENSE.txt')+'*/\n'+script;
    if(/<\/script/i.test(script))throw Error('Unexpected HTML in '+file);
    return '<script'+attrs+'>\n'+script+'\n</script>'
  });
 fs.writeFileSync('ChronoLens.html',result);
 console.log('ChronoLens.html ready')
}
pack().catch(e=>{console.error(e);process.exitCode=1});
