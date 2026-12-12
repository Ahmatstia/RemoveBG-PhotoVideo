"use client";

import { Download,PenLine,Redo2,Trash2,Undo2 } from "lucide-react";
import { useEffect,useMemo,useRef,useState,type KeyboardEvent,type PointerEvent } from "react";
import { MAX_POINTS,MAX_STROKES,PAD_HEIGHT,PAD_WIDTH,type Point,type Stroke,signaturePng,strokePath } from "./signature-renderer";
import "./signature-pad.css";

export function SignaturePad({disabled=false,onUse}:{disabled?:boolean;onUse?:(file:File)=>Promise<void>}){
  const [strokes,setStrokes]=useState<Stroke[]>([]);
  const [undo,setUndo]=useState<Stroke[][]>([]);
  const [redo,setRedo]=useState<Stroke[][]>([]);
  const [active,setActive]=useState<Stroke|null>(null);
  const [color,setColor]=useState<Stroke["color"]>("#17211e");
  const [width,setWidth]=useState(3);
  const [working,setWorking]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [ready,setReady]=useState(false);
  const [result,setResult]=useState<{url:string;file:File}|null>(null);
  const [cursor,setCursor]=useState<Point>({x:150,y:200});
  const [focused,setFocused]=useState(false);
  const gesture=useRef<{pointer:number|null;stroke:Stroke}|null>(null);
  const committed=useRef<Stroke[]>([]);
  const svg=useRef<SVGSVGElement>(null);
  const revision=useRef(0),saved=useRef(0),mounted=useRef(true);
  const [dirty,setDirty]=useState(false);
  const paths=useMemo(()=>strokes.map(stroke=>({...stroke,path:strokePath(stroke.points)})),[strokes]);
  const blocked=!ready||!!working||!!active;
  const pointCount=strokes.reduce((sum,stroke)=>sum+stroke.points.length,0);
  useEffect(()=>{mounted.current=true;setReady(true);return ()=>{mounted.current=false;revision.current++;};},[]);
  useEffect(()=>()=>{if(result)URL.revokeObjectURL(result.url);},[result]);
  useEffect(()=>{
    if(!dirty)return;
    const warn=(event:BeforeUnloadEvent)=>{event.preventDefault();event.returnValue="";};window.addEventListener("beforeunload",warn);return ()=>window.removeEventListener("beforeunload",warn);
  },[dirty]);
  function changed(){revision.current++;setDirty(committed.current.length>0);setResult(null);setError("");setNotice("");}
  function commit(next:Stroke[]){const previous=committed.current;setUndo(history=>[...history,previous].slice(-50));setRedo([]);committed.current=next;setStrokes(next);changed();}
  function undoStroke(){if(blocked||!undo.length)return;const previous=undo[undo.length-1],present=committed.current;setRedo(history=>[...history,present].slice(-50));setUndo(history=>history.slice(0,-1));committed.current=previous;setStrokes(previous);changed();}
  function redoStroke(){if(blocked||!redo.length)return;const next=redo[redo.length-1],present=committed.current;setUndo(history=>[...history,present].slice(-50));setRedo(history=>history.slice(0,-1));committed.current=next;setStrokes(next);changed();}
  function point(event:{clientX:number;clientY:number}):Point|null {
    const bounds=svg.current?.getBoundingClientRect();if(!bounds?.width||!bounds.height)return null;
    return {x:Math.max(0,Math.min(PAD_WIDTH,(event.clientX-bounds.left)/bounds.width*PAD_WIDTH)),y:Math.max(0,Math.min(PAD_HEIGHT,(event.clientY-bounds.top)/bounds.height*PAD_HEIGHT))};
  }
  function begin(at:Point,pointer:number|null){
    if(!ready||working||gesture.current)return false;
    if(committed.current.length>=MAX_STROKES||pointCount>=MAX_POINTS){setError("Batas gambar tercapai. Urungkan/hapus goresan, atau unduh tanda tangan yang sudah dibuat.");return false;}
    gesture.current={pointer,stroke:{points:[at],color,width}};setActive(gesture.current.stroke);setCursor(at);setResult(null);setNotice("");setError("");setDirty(true);return true;
  }
  function finish(){
    if(!gesture.current)return;const stroke=gesture.current.stroke;gesture.current=null;setActive(null);commit([...committed.current,stroke]);
  }
  function append(at:Point){
    const current=gesture.current;if(!current)return;
    const previous=current.stroke.points[current.stroke.points.length-1];if(Math.hypot(at.x-previous.x,at.y-previous.y)<.75)return;
    const count=committed.current.reduce((sum,stroke)=>sum+stroke.points.length,0)+current.stroke.points.length;
    if(count>=MAX_POINTS){finish();setError("Batas 20.000 titik tercapai. Goresan terakhir disimpan; unduh atau kurangi goresan.");return;}
    current.stroke.points.push(at);setActive({...current.stroke,points:[...current.stroke.points]});setCursor(at);
  }
  function pointerDown(event:PointerEvent<SVGSVGElement>){
    if(event.button!==0)return;const at=point(event);if(!at)return;
    event.preventDefault();event.currentTarget.focus({preventScroll:true});if(begin(at,event.pointerId))event.currentTarget.setPointerCapture(event.pointerId);
  }
  function pointerMove(event:PointerEvent<SVGSVGElement>){
    if(gesture.current?.pointer!==event.pointerId)return;
    const samples=event.nativeEvent.getCoalescedEvents?.()??[];
    for(const sample of samples.length?samples:[event]){const at=point(sample);if(at)append(at);}
  }
  function pointerUp(event:PointerEvent<SVGSVGElement>){if(gesture.current?.pointer!==event.pointerId)return;const at=point(event);if(at)append(at);finish();}
  function keyboard(event:KeyboardEvent<SVGSVGElement>){
    if(!ready||working)return;
    if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="z"){event.preventDefault();if(event.shiftKey)redoStroke();else undoStroke();return;}
    if(event.key===" "){event.preventDefault();if(event.repeat)return;if(gesture.current?.pointer===null)finish();else if(!gesture.current)begin(cursor,null);return;}
    if(event.key==="Enter"){event.preventDefault();if(gesture.current?.pointer===null)finish();return;}
    if(event.key==="Escape"&&gesture.current?.pointer===null){gesture.current=null;setActive(null);setDirty(committed.current.length>0&&revision.current!==saved.current);return;}
    const delta=event.shiftKey?2:10;
    const moves:Record<string,Point>={ArrowLeft:{x:-delta,y:0},ArrowRight:{x:delta,y:0},ArrowUp:{x:0,y:-delta},ArrowDown:{x:0,y:delta}};
    const move=moves[event.key];if(!move||gesture.current?.pointer!==undefined&&gesture.current?.pointer!==null)return;
    event.preventDefault();const next={x:Math.max(0,Math.min(PAD_WIDTH,cursor.x+move.x)),y:Math.max(0,Math.min(PAD_HEIGHT,cursor.y+move.y))};setCursor(next);if(gesture.current)append(next);
  }
  async function output(use:boolean){
    if(blocked||!strokes.length||(use&&disabled))return;const current=revision.current;
    setWorking(use?"Memasang PNG ke editor…":"Membuat PNG transparan…");setError("");setNotice("");
    try{
      const blob=await signaturePng(committed.current);
      if(!mounted.current||current!==revision.current)return;
      const file=new File([blob],"tanda-tangan.png",{type:"image/png"});
      const url=URL.createObjectURL(blob);setResult({url,file});
      if(use&&onUse){await onUse(file);if(mounted.current)setNotice("Tanda tangan siap di editor. Pilih PDF lalu klik Tanda tangan untuk menempatkannya.");}
      else{const link=document.createElement("a");link.href=url;link.download=file.name;document.body.appendChild(link);link.click();link.remove();setNotice("PNG transparan sudah disiapkan untuk diunduh.");}
      if(mounted.current&&current===revision.current){saved.current=current;setDirty(false);}
    }catch(reason){if(mounted.current)setError(reason instanceof Error?reason.message:"Tanda tangan belum dapat disimpan. Gambar tetap tersedia; coba lagi.");}
    finally{if(mounted.current)setWorking("");}
  }
  return <section className="sp-pad" aria-label="Pembuat tanda tangan">
    <header><div><h2>Buat tanda tangan</h2><p>Gambar dengan mouse, pena, atau jari. Hasil PNG berlatar transparan dan dipotong mengikuti goresan.</p></div><PenLine size={24}/></header>
    <div className="sp-toolbar"><fieldset disabled={blocked}><legend>Warna tinta</legend><label><input type="radio" name="signature-ink" checked={color==="#17211e"} onChange={()=>setColor("#17211e")}/>Hitam</label><label><input type="radio" name="signature-ink" checked={color==="#174ea6"} onChange={()=>setColor("#174ea6")}/>Biru</label></fieldset><label>Ketebalan goresan<select aria-label="Ketebalan goresan" disabled={blocked} value={width} onChange={event=>setWidth(Number(event.target.value))}>{[[2,"Tipis"],[3,"Sedang"],[5,"Tebal"],[7,"Sangat tebal"]].map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label><div className="sp-history"><button type="button" disabled={blocked||!undo.length} onClick={undoStroke}><Undo2 size={15}/>Urungkan goresan</button><button type="button" disabled={blocked||!redo.length} onClick={redoStroke}><Redo2 size={15}/>Ulangi goresan</button><button type="button" disabled={blocked||!strokes.length} onClick={()=>commit([])}><Trash2 size={15}/>Hapus semua</button></div></div>
    <div className="sp-paper"><svg ref={svg} viewBox={`0 0 ${PAD_WIDTH} ${PAD_HEIGHT}`} role="group" aria-label="Area menggambar tanda tangan" aria-describedby="signature-pad-help" tabIndex={0} onFocus={()=>setFocused(true)} onBlur={()=>{setFocused(false);if(gesture.current?.pointer===null)finish();}} onPointerDown={pointerDown} onPointerMove={pointerMove} onPointerUp={pointerUp} onPointerCancel={event=>{if(gesture.current?.pointer===event.pointerId)finish();}} onLostPointerCapture={event=>{if(gesture.current?.pointer===event.pointerId)finish();}} onKeyDown={keyboard}>
      {paths.map((stroke,index)=><path key={index} d={stroke.path} fill="none" stroke={stroke.color} strokeWidth={stroke.width} strokeLinecap="round" strokeLinejoin="round"/>)}
      {active&&<path d={strokePath(active.points)} fill="none" stroke={active.color} strokeWidth={active.width} strokeLinecap="round" strokeLinejoin="round"/>}
      {focused&&(!gesture.current||gesture.current.pointer===null)&&<circle cx={cursor.x} cy={cursor.y} r={7} fill="none" stroke="#0d9488" strokeWidth={1}/>}<title>Area tanda tangan, latar transparan</title>
    </svg>{!strokes.length&&!active&&<span className="sp-placeholder">Tanda tangan di sini</span>}</div>
    <p id="signature-pad-help" className="sp-help">Garis panduan dan kursor tidak ikut diekspor. Keyboard: panah memindahkan kursor, Spasi mulai/akhiri goresan, Enter selesai, Esc batalkan. Shift + panah untuk langkah kecil.</p>
    <div className="sp-actions"><button type="button" className="secondary-button" disabled={blocked||!strokes.length} onClick={()=>void output(false)}><Download size={16}/>Unduh PNG transparan</button>{onUse&&<button type="button" className="primary-button" disabled={blocked||disabled||!strokes.length} onClick={()=>void output(true)}>Gunakan tanda tangan ini</button>}</div>
    {working&&<p className="sp-status" role="status">{working}</p>}{notice&&<p className="sp-status" role="status">{notice}</p>}{error&&<p className="sp-error" role="alert">{error}</p>}
    {result&&<figure className="sp-preview"><img src={result.url} alt="Pratinjau PNG tanda tangan transparan"/><figcaption>PNG hasil · {(result.file.size/1024).toFixed(1)} KB · tanpa latar putih</figcaption></figure>}
    <p className="sp-help">Warna/ketebalan berlaku untuk goresan berikutnya. Draf hanya ada di tab ini sampai diunduh atau dipasang ke editor. Maks. 200 goresan/20.000 titik, urungkan/ulangi sampai 50 langkah. Ini gambar tanda tangan, tanpa sertifikat digital.</p>
  </section>;
}
