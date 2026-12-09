import type { FFmpeg } from '@ffmpeg/ffmpeg';
let engine: FFmpeg | null = null;
let loading: Promise<FFmpeg> | null = null;
let generation = 0;
let listeners: ((message: string) => void)[] = [];
export function stopEngine() { generation++; engine?.terminate(); engine = null; loading = null; }
export async function getEngine(log: (message:string) => void, progress:(value:number)=>void) {
  if (engine?.loaded) return engine;
  if (loading) return loading;
  const currentGeneration = generation;
  loading = (async () => {
    log('Загружаем видеодвижок — около 32 МБ. Это нужно только при первом запуске.');
    const {FFmpeg} = await import('@ffmpeg/ffmpeg');
    const ff = new FFmpeg(); engine = ff;
    ff.on('log', ({message}) => { log(message); listeners.forEach(fn=>fn(message)); });
    ff.on('progress', ({progress:p}) => progress(Math.max(0,Math.min(99,Math.round(p*100)))));
    const parts = await Promise.all([0,1,2,3].map(async n => {
      const r = await fetch(`/ffmpeg/core-${n}.bin`); if (!r.ok) throw new Error('Не удалось загрузить видеодвижок. Обновите страницу.'); return r.arrayBuffer();
    }));
    if (currentGeneration !== generation) throw new Error('Обработка остановлена.');
    const wasmURL = URL.createObjectURL(new Blob(parts,{type:'application/wasm'}));
    try { await ff.load({classWorkerURL: `${location.origin}/ffmpeg/worker.js`, coreURL:`${location.origin}/ffmpeg/ffmpeg-core.js`, wasmURL}); }
    finally { URL.revokeObjectURL(wasmURL); }
    return ff;
  })();
  try { return await loading; } catch(e) { stopEngine(); throw e; } finally { loading=null; }
}
export type Probe = {format?:{duration?:string;bit_rate?:string;size?:string};streams?:{codec_type?:string;codec_name?:string;width?:number;height?:number;avg_frame_rate?:string;nb_frames?:string}[]};
export async function runMedia(file: File, mode:string, fps:string, crf:number, log:(s:string)=>void, progress:(n:number)=>void) {
  const ff = await getEngine(log,progress);
  const ext = (file.name.split('.').pop() || 'mp4').replace(/[^a-z0-9]/gi,'');
  const input = `input.${ext}`, output = 'result.mp4';
  const recent:string[]=[]; const capture=(s:string)=>{recent.push(s);if(recent.length>10)recent.shift();}; listeners.push(capture);
  try {
    await ff.writeFile(input, new Uint8Array(await file.arrayBuffer()));
    if(mode === 'inspect') {
      const code=await ff.ffprobe(['-v','error','-show_format','-show_streams','-of','json',input,'-o','probe.json']);
      // This core can report -1 after a successful ffprobe; validate its JSON output.
      if(code>0) throw new Error('Не удалось прочитать параметры файла.');
      const raw=await ff.readFile('probe.json','utf8'); await ff.deleteFile('probe.json');
      const probe = JSON.parse(raw as string) as Probe;
      if (!probe.streams?.length) throw new Error('В файле не найдены медиапотоки.');
      return {probe};
    }
    let args:string[];
    if(mode === 'prepare') {
      const vf='scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p' + (fps==='source'?'':`,fps=${fps}`);
      args=['-i',input,'-map','0:v:0','-map','0:a:0?','-vf',vf,'-c:v','libx264','-preset','veryfast','-crf',String(crf),'-maxrate','20M','-bufsize','40M','-profile:v','high','-level:v','4.2','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',output];
    } else {
      args=[...(mode==='fps'?['-itsscale','2']:[]),'-i',input,'-map','0:v:0','-map','0:a:0?','-c','copy','-movflags',mode==='editing-news'?'-faststart':'+faststart',output];
    }
    const code=await ff.exec(args);
    if(code!==0) throw new Error(`Обработка не завершена. ${recent.slice(-3).join(' ').slice(-350)}`);
    const data=await ff.readFile(output);
    if(typeof data==='string') throw new Error('Не удалось получить видео.');
    const blob=new Blob([new Uint8Array(data) as BlobPart],{type:'video/mp4'});
    return {file:new File([blob], `${file.name.replace(/\.[^.]+$/,'')}_${mode}.mp4`,{type:'video/mp4'})};
  } finally {
    listeners=listeners.filter(fn=>fn!==capture);
    for(const name of [input,output,'probe.json']) { try { await ff.deleteFile(name); } catch {} }
  }
}
