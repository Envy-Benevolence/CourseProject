/* Local-only cursor magic. One animation loop, no network or dependencies. */
(() => {
  'use strict';
  const main = document.querySelector('#main');
  if (!main) return;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const pointer = matchMedia('(hover: hover) and (pointer: fine)');
  let current = null, dispose = () => {};
  const clamp = (n, a, b) => Math.max(a, Math.min(b, n));
  function mount(hero) {
    hero.classList.add('hero-enchanted');
    const hall = document.createElement('div'); hall.className = 'hero-hall-layer';
    const light = document.createElement('div'); light.className = 'hero-light-layer';
    const canvas = document.createElement('canvas'); canvas.className = 'hero-dust-layer';
    for (const node of [hall, light, canvas]) node.setAttribute('aria-hidden', 'true');
    hero.prepend(hall, light, canvas);
    const ctx = canvas.getContext('2d');
    let w = 1, h = 1, dpr = 1, raf = 0, last = 0, spawn = 0, active = false, visible = true;
    let tx = .78, ty = .5, x = tx, y = ty, glow = 0, lastX = 0, lastY = 0;
    let motes = [];
    const allowed = () => !motion.matches && pointer.matches && visible && !document.hidden;
    function resize() {
      const r = hero.getBoundingClientRect();
      w = Math.max(1, r.width); h = Math.max(1, r.height); dpr = Math.min(devicePixelRatio || 1, 2);
      canvas.width = Math.round(w*dpr); canvas.height = Math.round(h*dpr);
      if (ctx) ctx.setTransform(dpr,0,0,dpr,0,0);
    }
    function paintVars() {
      hero.style.setProperty('--hero-x', `${(x*100).toFixed(2)}%`);
      hero.style.setProperty('--hero-y', `${(y*100).toFixed(2)}%`);
      hero.style.setProperty('--hero-dx', `${((.5-x)*24*glow).toFixed(2)}px`);
      hero.style.setProperty('--hero-dy', `${((.5-y)*18*glow).toFixed(2)}px`);
      hero.style.setProperty('--hero-ax', `${((x-.5)*38*glow).toFixed(2)}px`);
      hero.style.setProperty('--hero-ay', `${((y-.5)*28*glow).toFixed(2)}px`);
      hero.style.setProperty('--hero-active', glow.toFixed(3));
    }
    function spark(px,py,burst=false) {
      if (motes.length >= 64) motes.shift();
      const a = Math.random()*Math.PI*2, r = Math.random()*(burst?26:11);
      motes.push({x:px+Math.cos(a)*r,y:py+Math.sin(a)*r,vx:Math.cos(a)*(8+Math.random()*17),vy:-12-Math.random()*25,life:0,max:.65+Math.random()*1.15,size:.55+Math.random()*1.7,star:Math.random()<.18});
    }
    function frame(t) {
      raf=0;
      if (!allowed()) { reset(); return; }
      const dt = last ? clamp((t-last)/1000, .001, .045) : .016; last=t;
      const ease=1-Math.exp(-dt*10);
      x+=(tx-x)*ease; y+=(ty-y)*ease; glow+=((active?1:0)-glow)*(1-Math.exp(-dt*(active?5:3.3)));
      if(!active && glow<.005)glow=0;
      paintVars();
      if(ctx){
        ctx.clearRect(0,0,w,h);
        if(active){spawn+=dt; while(spawn>.075){spawn-=.075;spark(x*w,y*h);}}
        motes=motes.filter(p=>p.life<p.max);
        for(const p of motes){
          p.life+=dt; p.x+=p.vx*dt; p.y+=p.vy*dt;
          const k=clamp(p.life/p.max,0,1), alpha=Math.sin(Math.PI*k)*.82;
          ctx.globalAlpha=alpha;ctx.fillStyle='#ffe1a0';ctx.shadowColor='#f5c77e';ctx.shadowBlur=8;
          ctx.beginPath();
          if(p.star){const s=p.size*2.3;ctx.moveTo(p.x,p.y-s);ctx.lineTo(p.x+s*.23,p.y-s*.23);ctx.lineTo(p.x+s,p.y);ctx.lineTo(p.x+s*.23,p.y+s*.23);ctx.lineTo(p.x,p.y+s);ctx.lineTo(p.x-s*.23,p.y+s*.23);ctx.lineTo(p.x-s,p.y);ctx.lineTo(p.x-s*.23,p.y-s*.23);ctx.closePath();}
          else ctx.arc(p.x,p.y,p.size,0,Math.PI*2);
          ctx.fill();
        }
        ctx.globalAlpha=1;ctx.shadowBlur=0;
      }
      if(active||glow>0||motes.length)raf=requestAnimationFrame(frame);else last=0;
    }
    function wake(){if(!raf&&allowed())raf=requestAnimationFrame(frame);}
    function move(e){
      if(e.pointerType==='touch'||!allowed())return;
      const r=hero.getBoundingClientRect();
      tx=clamp((e.clientX-r.left)/r.width,0,1);ty=clamp((e.clientY-r.top)/r.height,0,1);
      if(!active){x=tx;y=ty;lastX=e.clientX;lastY=e.clientY;active=true;for(let i=0;i<7;i++)spark(tx*w,ty*h,true);}
      const dist=Math.hypot(e.clientX-lastX,e.clientY-lastY);
      if(dist>17){for(let i=0;i<Math.min(4,Math.floor(dist/17));i++)spark(tx*w,ty*h);lastX=e.clientX;lastY=e.clientY;}
      wake();
    }
    function leave(){active=false;tx=.78;ty=.5;spawn=0;wake();}
    function reset(){if(raf)cancelAnimationFrame(raf);raf=0;last=0;active=false;glow=0;motes=[];spawn=0;x=tx=.78;y=ty=.5;paintVars();if(ctx)ctx.clearRect(0,0,w,h);}
    const ro=new ResizeObserver(resize);ro.observe(hero);resize();
    const io=new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;if(!visible)reset();});io.observe(hero);
    const change=()=>{if(!allowed())reset();};
    hero.addEventListener('pointerenter',move);hero.addEventListener('pointermove',move);hero.addEventListener('pointerleave',leave);hero.addEventListener('pointercancel',leave);
    motion.addEventListener('change',change);pointer.addEventListener('change',change);document.addEventListener('visibilitychange',change);
    return ()=>{reset();ro.disconnect();io.disconnect();hero.removeEventListener('pointerenter',move);hero.removeEventListener('pointermove',move);hero.removeEventListener('pointerleave',leave);hero.removeEventListener('pointercancel',leave);motion.removeEventListener('change',change);pointer.removeEventListener('change',change);document.removeEventListener('visibilitychange',change);};
  }
  function sync(){const next=main.querySelector('.atlas-hero');if(next===current)return;dispose();current=next;dispose=next?mount(next):()=>{};}
  new MutationObserver(sync).observe(main,{childList:true});sync();
})();
