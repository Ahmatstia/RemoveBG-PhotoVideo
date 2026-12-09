export const MAX_SCRIPT_LENGTH=50000;
export function practiceClock(seconds:number):string {
  const ticks=Number.isFinite(seconds)?Math.max(0,Math.floor(seconds)):0;
  return `${Math.floor(ticks/60).toString().padStart(2,"0")}:${(ticks%60).toString().padStart(2,"0")}`;
}
export function targetSeconds(minutes:string):number|null {
  const value=Number(minutes);
  return minutes.trim()&&Number.isFinite(value)&&value>=.5&&value<=30&&Number.isInteger(value*2)?value*60:null;
}
export function promptPosition(position:number,maximum:number,speed:number,deltaMs:number):number {
  if(![position,maximum,speed,deltaMs].every(Number.isFinite))return 0;
  const limit=Math.max(0,maximum),step=Math.max(0,Math.min(100,deltaMs))/1000*Math.max(0,Math.min(100,speed));
  return Math.max(0,Math.min(limit,position+step));
}
