export const PAD_WIDTH=1000;
export const PAD_HEIGHT=400;
export const MAX_STROKES=200;
export const MAX_POINTS=20000;
export type Point={x:number;y:number};
export type Stroke={points:Point[];color:"#17211e"|"#174ea6";width:number};

export function strokePath(points:Point[]):string {
  if(!points.length)return "";
  const [first]=points;
  if(points.length===1)return `M ${first.x} ${first.y} l .001 0`;
  let path=`M ${first.x} ${first.y}`;
  for(let index=1;index<points.length-1;index++){
    const point=points[index],next=points[index+1];
    path+=` Q ${point.x} ${point.y} ${(point.x+next.x)/2} ${(point.y+next.y)/2}`;
  }
  const last=points[points.length-1];
  return path+` L ${last.x} ${last.y}`;
}

export async function signaturePng(strokes:Stroke[]):Promise<Blob> {
  const points=strokes.flatMap(stroke=>stroke.points);
  if(!strokes.length||strokes.length>MAX_STROKES||!points.length||points.length>MAX_POINTS)throw new Error("Gambar tanda tangan terlebih dahulu. Maksimal 200 goresan dan 20.000 titik.");
  if(strokes.some(stroke=>!["#17211e","#174ea6"].includes(stroke.color)||![2,3,5,7].includes(stroke.width))||points.some(point=>!Number.isFinite(point.x)||!Number.isFinite(point.y)||point.x<0||point.x>PAD_WIDTH||point.y<0||point.y>PAD_HEIGHT))throw new Error("Goresan tidak valid. Urungkan goresan terakhir atau gambar ulang.");
  const canvas=document.createElement("canvas");canvas.width=PAD_WIDTH*2;canvas.height=PAD_HEIGHT*2;
  const context=canvas.getContext("2d",{willReadFrequently:true});
  if(!context)throw new Error("Browser belum dapat membuat gambar tanda tangan. Coba muat ulang halaman.");
  context.scale(2,2);context.lineCap="round";context.lineJoin="round";
  for(const stroke of strokes){context.strokeStyle=stroke.color;context.lineWidth=stroke.width;context.stroke(new Path2D(strokePath(stroke.points)));}
  const pixels=context.getImageData(0,0,canvas.width,canvas.height).data;
  let left=canvas.width,top=canvas.height,right=-1,bottom=-1;
  for(let y=0;y<canvas.height;y++)for(let x=0;x<canvas.width;x++)if(pixels[(y*canvas.width+x)*4+3]){left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x);bottom=Math.max(bottom,y);}
  if(right<left||bottom<top)throw new Error("Tanda tangan belum terlihat. Buat goresan di area gambar.");
  left=Math.max(0,left-16);top=Math.max(0,top-16);right=Math.min(canvas.width-1,right+16);bottom=Math.min(canvas.height-1,bottom+16);
  const output=document.createElement("canvas");output.width=right-left+1;output.height=bottom-top+1;
  const cropped=output.getContext("2d");if(!cropped)throw new Error("PNG belum dapat dibuat. Coba kembali.");
  cropped.drawImage(canvas,left,top,output.width,output.height,0,0,output.width,output.height);
  const blob=await new Promise<Blob>((resolve,reject)=>{output.toBlob(result=>result?resolve(result):reject(new Error("Penyimpanan PNG gagal. Gambar tetap tersedia; coba lagi.")),"image/png");});
  if(blob.type!=="image/png"||!blob.size||blob.size>5*1048576)throw new Error("PNG belum valid atau melebihi 5 MB. Kurangi goresan lalu coba lagi.");
  return blob;
}
