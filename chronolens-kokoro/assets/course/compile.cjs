const fs=require('node:fs'),path=require('node:path');
const json=path.join(__dirname,'lesson.json');
require('node:child_process').execFileSync(process.execPath,[path.join(__dirname,'validate.cjs'),json],{stdio:'inherit'});
const data=JSON.parse(fs.readFileSync(json,'utf8'));
fs.writeFileSync(path.join(__dirname,'lesson.js'),'const DEMO_LESSON_SCHEMA = '+JSON.stringify(data,null,2)+';\n');
