"use client";

import { Download,Pause,Play,RotateCcw,Square } from "lucide-react";
import { useEffect,useLayoutEffect,useRef,useState } from "react";
import { type RecorderState } from "./recorder";
import { MAX_SCRIPT_LENGTH,practiceClock,promptPosition,targetSeconds } from "./practice-model";
import "./practice-panel.css";

type Props={visible:boolean;recordingState:RecorderState;recordingElapsed:number;onPauseRecording:()=>void;onResumeRecording:()=>void;onStopRecording:()=>void;onValidityChange:(valid:boolean)=>void};
export function PracticePanel({visible,recordingState,recordingElapsed,onPauseRecording,onResumeRecording,onStopRecording,onValidityChange}:Props){
  const [text,setText]=useState("");
  const [fontSize,setFontSize]=useState(28);
  const [speed,setSpeed]=useState(35);
  const [auto,setAuto]=useState(true);
  const [target,setTarget]=useState("5");
  const [manual,setManual]=useState<"idle"|"running"|"paused"|"finished">("idle");
  const [manualElapsed,setManualElapsed]=useState(0);
  const [linked,setLinked]=useState(false);
  const [sessionTarget,setSessionTarget]=useState<number|null>(null);
  const [editorOpen,setEditorOpen]=useState(true);
  const [atEnd,setAtEnd]=useState(false);
  const [scrollEpoch,setScrollEpoch]=useState(0);
  const [dirty,setDirty]=useState(false);
  const [notice,setNotice]=useState("");
  const viewport=useRef<HTMLDivElement>(null);
  const manualClock=useRef({elapsed:0,since:0,running:false});
  const previousRecording=useRef<RecorderState>(recordingState);
  const pendingRatio=useRef<number|null>(null);
  const urls=useRef(new Set<string>());
  const recordBusy=["recording","paused","stopping"].includes(recordingState);
  const running=linked?recordingState==="recording":manual==="running";
  const busy=recordBusy||manual==="running"||manual==="paused";
  const elapsed=linked?recordingElapsed:manualElapsed;
  const targetTime=targetSeconds(target);
  const finished=linked?recordingState==="done":manual==="finished";
  const goal=busy||finished?sessionTarget??targetTime:targetTime;
  const exceeded=goal!==null&&elapsed>=goal;
  useEffect(()=>onValidityChange(targetTime!==null),[targetTime,onValidityChange]);

  function pauseManual(){
    if(manual!=="running")return;
    manualClock.current.elapsed+=performance.now()-manualClock.current.since;
    manualClock.current.running=false;
    setManualElapsed(manualClock.current.elapsed/1000);setManual("paused");
  }
  useEffect(()=>{
    const previous=previousRecording.current;previousRecording.current=recordingState;
    if(visible&&recordingState==="recording"&&previous!=="recording"&&previous!=="paused"){
      setLinked(true);setManual("idle");manualClock.current={elapsed:0,since:0,running:false};setManualElapsed(0);setEditorOpen(false);setAtEnd(false);
      setSessionTarget(targetTime);
      if(viewport.current)viewport.current.scrollTop=0;
    }
  },[recordingState,visible]);
  useEffect(()=>{if(!visible&&manual==="running")pauseManual();},[visible,manual]);
  useEffect(()=>{
    if(!visible&&linked&&!recordBusy){manualClock.current={elapsed:recordingElapsed*1000,since:0,running:false};setManualElapsed(recordingElapsed);setManual("finished");setLinked(false);}
  },[visible,linked,recordBusy,recordingElapsed]);
  useEffect(()=>{
    if(manual!=="running"||linked)return;
    const timer=setInterval(()=>{if(manualClock.current.running)setManualElapsed((manualClock.current.elapsed+performance.now()-manualClock.current.since)/1000);},100);
    return ()=>clearInterval(timer);
  },[manual,linked]);
  useLayoutEffect(()=>{
    if(!visible||!running||!auto||!text.trim())return;
    let frame=0,last=performance.now(),position=viewport.current?.scrollTop??0,rendered=position;
    function scroll(){
      const now=performance.now(),delta=now-last;last=now;
      const area=viewport.current;
      if(area&&document.visibilityState==="visible"){
        const maximum=Math.max(0,area.scrollHeight-area.clientHeight);
        if(Math.abs(area.scrollTop-rendered)>1)position=area.scrollTop;
        position=promptPosition(position,maximum,speed,delta);area.scrollTop=position;rendered=area.scrollTop;
        if(maximum>0&&area.scrollTop>=maximum-1){setAtEnd(true);setAuto(false);return;}
      }
      frame=requestAnimationFrame(scroll);
    }
    frame=requestAnimationFrame(scroll);return ()=>cancelAnimationFrame(frame);
  },[visible,running,auto,speed,text,scrollEpoch]);
  useEffect(()=>{
    if(pendingRatio.current===null||!viewport.current)return;
    const area=viewport.current;area.scrollTop=pendingRatio.current*Math.max(0,area.scrollHeight-area.clientHeight);pendingRatio.current=null;
  },[fontSize]);
  useEffect(()=>{
    if(!dirty)return;
    const warn=(event:BeforeUnloadEvent)=>{event.preventDefault();event.returnValue="";};window.addEventListener("beforeunload",warn);return ()=>window.removeEventListener("beforeunload",warn);
  },[dirty]);
  useEffect(()=>()=>{urls.current.forEach(url=>URL.revokeObjectURL(url));},[]);
  function startManual(){
    if(recordBusy||targetTime===null)return;
    manualClock.current={elapsed:0,since:performance.now(),running:true};setManualElapsed(0);setLinked(false);setManual("running");setEditorOpen(false);setAtEnd(false);setNotice("");
    setSessionTarget(targetTime);
    if(viewport.current)viewport.current.scrollTop=0;
  }
  function resumeManual(){if(manual!=="paused"||recordBusy)return;manualClock.current.since=performance.now();manualClock.current.running=true;setManual("running");}
  function stopManual(){
    if(manual!=="running"&&manual!=="paused")return;
    if(manual==="running")manualClock.current.elapsed+=performance.now()-manualClock.current.since;
    manualClock.current.running=false;
    setManualElapsed(manualClock.current.elapsed/1000);setManual("finished");
  }
  function manualScroll(){setAuto(false);setAtEnd(false);}
  function rewind(){viewport.current?.scrollTo({top:0,behavior:"instant"});setAtEnd(false);setScrollEpoch(value=>value+1);}
  function resizeText(value:number){
    if(viewport.current){const area=viewport.current;pendingRatio.current=area.scrollTop/Math.max(1,area.scrollHeight-area.clientHeight);}
    setFontSize(value);
  }
  function editTarget(value:string){setTarget(value);onValidityChange(targetSeconds(value)!==null);}
  function download(){
    if(!text.trim())return;
    try{
      const url=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));urls.current.add(url);
      const link=document.createElement("a");link.href=url;link.download="naskah-presentasi.txt";document.body.appendChild(link);link.click();link.remove();
      setDirty(false);setNotice("Naskah TXT disiapkan untuk diunduh.");
      setTimeout(()=>{URL.revokeObjectURL(url);urls.current.delete(url);},1000);
    }catch{setNotice("Naskah belum dapat diunduh. Teks tetap tersedia; coba lagi atau salin dari kolom naskah.");}
  }
  return <section className="tp-panel" hidden={!visible} aria-label="Latihan presentasi">
    <header><h2>Latihan presentasi</h2><p>Atur bacaan dan waktumu. Latihan bisa berjalan tanpa rekaman; mulai merekam jika ingin menyimpan webcam dan suara.</p></header>
    <details className="tp-editor" open={editorOpen} onToggle={event=>setEditorOpen(event.currentTarget.open)}><summary>Naskah presentasi <span>{text.length.toLocaleString("id-ID")}/{MAX_SCRIPT_LENGTH.toLocaleString("id-ID")} karakter</span></summary><label htmlFor="practice-script">Tempel atau ketik naskah<textarea id="practice-script" value={text} maxLength={MAX_SCRIPT_LENGTH} disabled={busy} placeholder="Selamat pagi. Pada presentasi ini saya akan menjelaskan…" onChange={event=>{setText(event.target.value);setDirty(!!event.target.value);setNotice("");setAtEnd(false);if(viewport.current)viewport.current.scrollTop=0;}}/></label><button type="button" className="secondary-button" disabled={!text.trim()} onClick={download}><Download size={14}/>Unduh naskah TXT</button><p>Naskah hanya berada di tab ini. Unduh TXT sebelum menutup atau memuat ulang halaman.</p></details>
    <div className="tp-settings"><label>Ukuran tulisan<select aria-label="Ukuran tulisan naskah" value={fontSize} onChange={event=>resizeText(Number(event.target.value))}>{[20,24,28,32,40,48].map(size=><option key={size} value={size}>{size} px</option>)}</select></label><label>Kecepatan gulir <output>{speed} px/detik</output><input aria-label="Kecepatan gulir" type="range" min={10} max={100} step={5} value={speed} onChange={event=>setSpeed(Number(event.target.value))}/></label><label>Target durasi (menit)<input aria-label="Target durasi latihan (menit)" type="number" min={.5} max={30} step={.5} disabled={busy} value={target} onChange={event=>editTarget(event.target.value)}/></label></div>
    {targetTime===null&&<p className="tp-error" role="alert">Target harus 0,5–30 menit, dengan kelipatan 0,5 menit.</p>}
    <div className={`tp-timing${exceeded?" exceeded":""}`}><div><span>{linked?"Waktu rekaman":"Waktu latihan"}</span><output aria-live="off" aria-label="Waktu latihan">{practiceClock(elapsed)}</output></div><div><span>Target sesi</span><b>{goal===null?"—":practiceClock(goal)}</b></div><div><span>{exceeded?"Melewati target":"Sisa waktu"}</span><output aria-live="off" aria-label="Selisih target durasi">{goal===null?"—":practiceClock(Math.abs(goal-elapsed))}</output></div></div>
    {goal!==null&&<progress aria-label="Progres target durasi" max={goal} value={Math.min(goal,elapsed)}/>}
    <p className={exceeded?"tp-target exceeded":"tp-target"} role="status">{exceeded?"Target durasi sudah terlewati. Latihan/rekaman tetap berjalan sampai kamu menghentikannya.":linked?"Timer dan jeda mengikuti rekaman webcam.":manual==="running"?"Latihan berjalan. Waktu jeda tidak dihitung.":manual==="paused"?"Latihan dijeda. Lanjutkan saat kamu siap.":finished?"Latihan selesai. Kamu bisa mengulang sesi dari awal.":"Mulai latihan untuk menjalankan timer. Waktu jeda tidak dihitung."}</p>
    <div className="tp-actions">{recordBusy?<>
      {recordingState==="recording"&&<button type="button" className="secondary-button" onClick={onPauseRecording}><Pause size={15}/>Jeda rekaman</button>}
      {recordingState==="paused"&&<button type="button" className="primary-button" onClick={onResumeRecording}><Play size={15}/>Lanjutkan rekaman</button>}
      <button type="button" className="secondary-button" disabled={recordingState==="stopping"} onClick={onStopRecording}><Square size={14}/>{recordingState==="stopping"?"Menyimpan rekaman…":"Selesaikan rekaman"}</button>
    </>:<>
      {(linked||manual==="idle"||manual==="finished")&&<button type="button" className="primary-button" disabled={targetTime===null} onClick={startManual}><Play size={15}/>{finished?"Mulai latihan lagi":"Mulai latihan"}</button>}
      {!linked&&manual==="running"&&<button type="button" className="secondary-button" onClick={pauseManual}><Pause size={15}/>Jeda latihan</button>}
      {!linked&&manual==="paused"&&<button type="button" className="primary-button" onClick={resumeManual}><Play size={15}/>Lanjutkan latihan</button>}
      {!linked&&(manual==="running"||manual==="paused")&&<button type="button" className="secondary-button" onClick={stopManual}><Square size={14}/>Selesai latihan</button>}
    </>}</div>
    {finished&&<p className="tp-summary" aria-label="Ringkasan latihan">Sesi selesai dalam <b>{practiceClock(elapsed)}</b> (target {goal===null?"—":practiceClock(goal)}). {goal===null?"":exceeded?`Melewati target ${practiceClock(elapsed-goal)}.`:`Sisa target ${practiceClock(goal-elapsed)}.`}</p>}
    <div className="tp-reading-controls"><label><input type="checkbox" checked={auto} onChange={event=>{setAuto(event.target.checked);setAtEnd(false);}}/>Gulir otomatis</label><button type="button" onClick={rewind}><RotateCcw size={14}/>Ke awal naskah</button></div>
    <div ref={viewport} className="tp-reader" role="region" aria-label="Pembaca naskah" tabIndex={0} onWheel={manualScroll} onTouchStart={manualScroll} onKeyDown={event=>{if(["ArrowDown","ArrowUp","PageDown","PageUp","Home","End"," "].includes(event.key))manualScroll();}}><div className="tp-script" style={{fontSize}}>{text||"Tempel naskah pada kolom di atas. Timer juga bisa digunakan untuk latihan berbicara tanpa naskah."}</div></div>
    <p className="tp-help">{atEnd?"Akhir naskah tercapai; timer tetap berjalan. ":""}Gulir dengan roda mouse, sentuhan atau keyboard untuk beralih ke manual. Centang kembali Gulir otomatis untuk melanjutkan dari posisi saat ini. Saat tab tidak terlihat, gulir dijeda; timer tetap berjalan.</p>
    <p className="tp-help">Mulai merekam akan mengulang timer dan posisi naskah dari awal. Dalam mode latihan, hanya webcam/suara yang direkam; naskah tidak ikut menjadi gambar video. Menutup atau mengganti mode tidak menyimpan naskah secara permanen.</p>
    {notice&&<p className="tp-notice" role="status">{notice}</p>}
  </section>;
}
