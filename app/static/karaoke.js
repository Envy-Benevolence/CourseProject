/* Karaoke timing: use the media clock, never a wall-clock timer. */
window.AtlasKaraoke=(()=>{
 function words(text){return Array.from(text.matchAll(/\S+/gu),m=>({start:m.index,end:m.index+m[0].length,text:m[0]}))}
 function weight(word){const letters=word.replace(/[^\p{L}\p{N}]/gu,'');const vowels=(letters.match(/[аеёиоуыэюяaeiouy]/gi)||[]).length;const digits=(letters.match(/\d/g)||[]).length;return Math.max(1,letters.length*.32+vowels*.8+digits*1.6)}
 // Detect long silences in PCM WAV. Keep short gaps between phonemes so the
 // reading cursor does not stutter. No model-specific timestamp is assumed.
 async function timeline(blob){try{
  const buf=await blob.arrayBuffer(),d=new DataView(buf),tag=i=>String.fromCharCode(...new Uint8Array(buf,i,4));if(d.byteLength<44||tag(0)!=='RIFF'||tag(8)!=='WAVE')return null;
  let fmt=null,data=null;for(let i=12;i+8<=d.byteLength;){const size=d.getUint32(i+4,true),end=i+8+size;if(end>d.byteLength)break;if(tag(i)==='fmt '&&size>=16)fmt={type:d.getUint16(i+8,true),channels:d.getUint16(i+10,true),rate:d.getUint32(i+12,true),bits:d.getUint16(i+22,true)};if(tag(i)==='data')data={start:i+8,size};i=end+(size%2)}
  if(!fmt||!data||fmt.type!==1||fmt.bits!==16||!fmt.rate||!fmt.channels)return null;
  const count=Math.floor(data.size/(2*fmt.channels)),step=Math.max(1,Math.round(fmt.rate*.025)),energy=[];let peak=0;
  for(let i=0;i<count;i+=step){let sum=0,n=0;for(let j=i;j<Math.min(count,i+step);j+=4){const v=d.getInt16(data.start+j*2*fmt.channels,true)/32768;sum+=v*v;n++}const rms=Math.sqrt(sum/Math.max(n,1));energy.push(rms);peak=Math.max(peak,rms)}
  if(peak<.0001)return null;const threshold=Math.max(.001,peak*.035),active=energy.map(x=>x>=threshold);let i=0;while(i<active.length){if(active[i]){i++;continue}let j=i;while(j<active.length&&!active[j])j++;if(i>0&&j<active.length&&j-i<7)for(let k=i;k<j;k++)active[k]=true;i=j}
  const elapsed=[0];for(let k=0;k<active.length;k++)elapsed.push(elapsed[k]+(active[k]?1:0));return elapsed.at(-1)?{elapsed,active,step:step/fmt.rate,total:elapsed.at(-1)}:null;
 }catch{return null}}
 function progress(time,duration,clock){if(clock){const frame=Math.max(0,time/clock.step),idx=Math.min(clock.active.length,Math.floor(frame));return Math.min(1,(clock.elapsed[idx]+(clock.active[idx]?frame-idx:0))/clock.total)}return Number.isFinite(duration)&&duration>0?Math.max(0,Math.min(1,time/duration)):0}
 function wordIndex(tokens,fraction){if(!tokens.length)return -1;const weights=tokens.map(t=>weight(t.text)),target=Math.min(.999999,Math.max(0,fraction))*weights.reduce((a,b)=>a+b,0);let sum=0;for(let i=0;i<weights.length;i++){sum+=weights[i];if(target<sum)return i}return weights.length-1}
 return {words,timeline,progress,wordIndex};
})();
