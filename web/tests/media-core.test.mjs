import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {prepareArgs} from '../lib/export-settings.ts';
import createFFmpegCore from '../node_modules/@ffmpeg/core/dist/esm/ffmpeg-core.js';

test('shipped WASM engine probes, remuxes and exports a real video',async()=>{
 // The browser-targeted core needs only this location metadata when tested in Node.
 globalThis.self={location:{href:import.meta.url}};
 const core=await createFFmpegCore({wasmBinary:new Uint8Array(await readFile(new URL('../node_modules/@ffmpeg/core/dist/esm/ffmpeg-core.wasm',import.meta.url)))});
 const logs=[];core.setLogger(({message})=>{logs.push(message);if(logs.length>10)logs.shift();});
 core.FS.writeFile('input.mp4',new Uint8Array(await readFile(new URL('../public/media/studio-demo.mp4',import.meta.url))));
 function probe(path){
  core.reset();core.ffprobe('-v','error','-show_format','-show_streams','-of','json',path,'-o','probe.json');
  // ffprobe in this pinned core can return -1 while writing valid metadata.
  const data=JSON.parse(core.FS.readFile('probe.json',{encoding:'utf8'}));
  core.FS.unlink('probe.json');assert.ok(data.streams.length>0);return data;
 }
 function exec(args){core.reset();core.exec(...args);assert.equal(core.ret,0,logs.join('\n'));}
 const input=probe('input.mp4');
 assert.equal(input.streams.find(s=>s.codec_type==='video').codec_name,'h264');
 exec(['-i','input.mp4','-map','0:v:0','-map','0:a:0?','-c','copy','-movflags','-faststart','editing-news.mp4']);
 const editing=probe('editing-news.mp4');assert.equal(editing.streams[0].nb_frames,input.streams[0].nb_frames);
 const mp4=core.FS.readFile('editing-news.mp4');const view=new DataView(mp4.buffer,mp4.byteOffset,mp4.byteLength);const atoms=[];
 for(let offset=0;offset+8<=mp4.length;){const size=view.getUint32(offset);if(size<8)break;atoms.push(String.fromCharCode(...mp4.subarray(offset+4,offset+8)));offset+=size;}
 assert.ok(atoms.indexOf('moov')>atoms.indexOf('mdat'));
 exec(['-itsscale','2','-i','input.mp4','-map','0:v:0','-map','0:a:0?','-c','copy','-movflags','+faststart','fps.mp4']);
 const fps=probe('fps.mp4');assert.equal(fps.streams[0].nb_frames,input.streams[0].nb_frames);assert.ok(Math.abs(Number(fps.format.duration)-2*Number(input.format.duration))<0.05);
 exec(prepareArgs('input.mp4','prepare.mp4'));
 const prepared=probe('prepare.mp4');const video=prepared.streams.find(s=>s.codec_type==='video');
 assert.equal(video.width,360);assert.equal(video.height,640);assert.equal(video.codec_name,'h264');assert.equal(prepared.streams.find(s=>s.codec_type==='audio').codec_name,'aac');
 for(const [width,height] of [[640,360],[480,480]]){
  const name=`source-${width}-${height}.mp4`;
  exec(['-f','lavfi','-i',`color=c=blue:s=${width}x${height}:r=24`,'-t','0.2','-c:v','libx264',name]);
  exec(prepareArgs(name,'sized.mp4'));
  const resized=probe('sized.mp4').streams.find(s=>s.codec_type==='video');
  assert.equal(resized.width,width);assert.equal(resized.height,height);
  core.FS.unlink('sized.mp4');core.FS.unlink(name);
 }
});
