window.checkDrawing=()=>{
 fixture=true;reset();last=0;
 const now=performance.now();
 for(let i=0;i<30;i++)accept({us:last+15000,mode:0,cycle:15,retry:0,lost:0,points:[[0,1,1,300+i*9,200+i*5,2500,5],[2,3,1,680-i*6,800-i*3,1750,3]]},now-435+i*15);
 render(now,true);set('state','Test fixture');
};
window.checkDrawing();
