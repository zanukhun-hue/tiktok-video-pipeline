/** Prepare an MP4 without scaling, cropping, padding or forcing a pixel aspect ratio. */
export function prepareArgs(input: string, output: string, fps = 'source', crf = 16): string[] {
  if (!['source','24','25','30','50','60'].includes(fps)) throw new Error('Недопустимая частота кадров.');
  if (!Number.isInteger(crf) || crf < 12 || crf > 28) throw new Error('CRF должен быть от 12 до 28.');
  const filter = fps === 'source' ? 'format=yuv420p' : `format=yuv420p,fps=${fps}`;
  return ['-i',input,'-map','0:v:0','-map','0:a:0?','-vf',filter,
    '-c:v','libx264','-preset','veryfast','-crf',String(crf),
    '-maxrate','20M','-bufsize','40M','-profile:v','high',
    '-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',output];
}
