import {mkdir,readFile,writeFile,copyFile,readdir} from 'node:fs/promises';
const out=new URL('../public/ffmpeg/',import.meta.url);
await mkdir(out,{recursive:true});
const wrapper=new URL('../node_modules/@ffmpeg/ffmpeg/dist/esm/',import.meta.url);
for(const name of await readdir(wrapper)){if(name.endsWith('.js'))await copyFile(new URL(name,wrapper),new URL(name,out));}
const core=new URL('../node_modules/@ffmpeg/core/dist/esm/',import.meta.url);
await copyFile(new URL('ffmpeg-core.js',core),new URL('ffmpeg-core.js',out));
const wasm=await readFile(new URL('ffmpeg-core.wasm',core));
const partSize=Math.ceil(wasm.length/4);
for(let n=0;n<4;n++)await writeFile(new URL(`core-${n}.bin`,out),wasm.subarray(n*partSize,(n+1)*partSize));
console.log(`Prepared FFmpeg core: ${wasm.length} bytes in four assets.`);
