import {test} from 'node:test';
import assert from 'node:assert/strict';
import {chunkPlan,CHUNK_SIZE,handleTikTok,validUploadURL} from '../lib/tiktok-api.ts';

test('TikTok trailing bytes are merged into the last chunk',()=>{
 assert.deepEqual(chunkPlan(CHUNK_SIZE*2+9),{chunkSize:CHUNK_SIZE,count:2});
 assert.deepEqual(chunkPlan(10),{chunkSize:10,count:1});
 assert.throws(()=>chunkPlan(0));assert.throws(()=>chunkPlan(4_000_000_001));
});
test('signed upload URL accepts only HTTPS TikTok hosts and video path',()=>{
 assert.equal(validUploadURL('https://upload.us.tiktokapis.com/video/?upload_id=1'),true);
 for(const url of ['https://eviltiktokapis.com/video/','http://upload.tiktokapis.com/video/','https://user@upload.tiktokapis.com/video/','https://upload.tiktokapis.com/other','https://upload.tiktokapis.com:444/video/'])assert.equal(validUploadURL(url),false,url);
});
test('cross origin calls are rejected before contacting TikTok',async()=>{
 const r=await handleTikTok(new Request('https://studio.example/api/tiktok?action=creator',{method:'POST',headers:{Origin:'https://another.example'}}));assert.equal(r.status,403);
});
test('missing token is a clear error',async()=>{
 const r=await handleTikTok(new Request('https://studio.example/api/tiktok?action=creator',{method:'POST'}));assert.equal(r.status,401);assert.match((await r.json()).error,/token/);
});
test('init requires explicit consent',async()=>{
 const r=await handleTikTok(new Request('https://studio.example/api/tiktok?action=init',{method:'POST',headers:{Authorization:'Bearer test-token','Content-Type':'application/json'},body:JSON.stringify({size:10,title:'Test',privacy:'SELF_ONLY',consent:false})}));assert.equal(r.status,400);assert.match((await r.json()).error,/Подтвердите/);
});
test('init rechecks creator restrictions and chunk plan with TikTok',async()=>{
 const original=globalThis.fetch;const calls=[];
 globalThis.fetch=async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return Response.json({error:{code:'ok'},data:calls.length===1?{privacy_level_options:['SELF_ONLY'],comment_disabled:true,duet_disabled:true,stitch_disabled:true}:{publish_id:'pub-test',upload_url:'https://upload.tiktokapis.com/video/?id=test'}});};
 try{
 const r=await handleTikTok(new Request('https://studio.example/api/tiktok?action=init',{method:'POST',headers:{Authorization:'Bearer test-token','Content-Type':'application/json'},body:JSON.stringify({size:CHUNK_SIZE*2+9,title:'Test',privacy:'SELF_ONLY',consent:true})}));assert.equal(r.status,200);assert.equal((await r.json()).count,2);assert.equal(calls[1].body.source_info.total_chunk_count,2);assert.equal(calls[1].body.post_info.disable_duet,true);assert.equal(calls[1].body.post_info.disable_comment,true);
 }finally{globalThis.fetch=original;}
});
test('chunk request rejects foreign hosts without uploading bytes',async()=>{
 const r=await handleTikTok(new Request('https://studio.example/api/tiktok?action=chunk',{method:'POST',headers:{'X-Upload-URL':'https://evil.example/video/','Content-Type':'video/mp4'},body:'test'}));assert.equal(r.status,400);
});
