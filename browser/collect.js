/* Public-page collection only. Generate config with python -m collector browser-script. */
(async () => {
  const config = /*__CONFIG__*/null;
  if (!config) throw Error('Generate a configured script first; see README');
  if (window.alibabaCollection?.running) throw Error('A collection is already running');
  const origins = new Set(config.targets.map(t => new URL(t.url).origin));
  if (origins.size !== 1 || !origins.has(location.origin)) throw Error('Open the target catalogue origin first');
  const host = config.adapter === 'router-switch' ? 'www.router-switch.com' : 'geizhals.eu';
  if (location.hostname !== host) throw Error('Profile adapter does not match this website');
  const job = window.alibabaCollection = {running:true,stop:false,completed:false,catalogue_complete:false,
    started_at:new Date().toISOString(),config,pages:[],products:[],details:[],errors:[]};
  const clean = e => (e?.textContent || '').replace(/\s+/g,' ').trim();
  const abs = (u,base) => u ? new URL(u,base).href : null;
  const canon = url => { const u=new URL(url);u.hash='';u.searchParams.sort();return u.href; };
  const panel=document.createElement('div');panel.style.cssText='position:fixed;top:10px;left:10px;z-index:2147483647;background:white;color:black;padding:12px;border:2px solid navy;font:14px Arial';
  const message=document.createElement('span'),download=document.createElement('a'),stop=document.createElement('button');
  download.textContent='Download checkpoint';download.style.margin='0 15px';stop.textContent='Stop';stop.onclick=()=>{job.stop=true;};panel.append(message,download,stop);document.body.append(panel);
  const checkpoint = () => {
    if(download.href.startsWith('blob:'))URL.revokeObjectURL(download.href);
    download.href=URL.createObjectURL(new Blob([JSON.stringify(job,null,2)],{type:'application/json'}));
    download.download='catalogue_'+config.adapter+'_'+job.started_at.replace(/[:.]/g,'-')+'.json';
  };
  const fetchDoc = async url => {
    if(job.stop)throw Error('Stopped by user');
    const u=new URL(url);if(u.origin!==location.origin)throw Error('Cross-origin catalogue or detail blocked');
    await new Promise(r=>setTimeout(r,Math.max(2500,config.delayMs)));
    if(job.stop)throw Error('Stopped by user');
    const response=await fetch(u.href,{signal:AbortSignal.timeout(45000)});
    if(!response.ok)throw Error('STOP HTTP '+response.status+'; Retry-After='+response.headers.get('Retry-After')+'; '+url);
    if(new URL(response.url).origin!==location.origin)throw Error('Unexpected redirect');
    const d=new DOMParser().parseFromString(await response.text(),'text/html');
    if(!d.querySelector('h1') || /just a moment|access denied|verify you are human|attention required|temporarily banned/i.test(d.title))throw Error('STOP unexpected or challenge page: '+url);
    return d;
  };
  const catalogue = (d,url,series) => config.adapter==='router-switch'
    ? [...d.querySelectorAll('li.product-item')].map(e=>({url:abs(e.querySelector('a.product-item-link')?.getAttribute('href'),url),title:clean(e.querySelector('a.product-item-link')),
      description:clean(e.querySelector('.product-item-description')),price:e.querySelector('[data-price-type="finalPrice"]')?.getAttribute('data-price-amount')||null,
      price_text:clean(e.querySelector('.price-final_price')),sku:e.querySelector('[data-product-sku]')?.getAttribute('data-product-sku')||null,
      thumbnail:abs(e.querySelector('img.product-image-photo')?.getAttribute('src'),url),series:[series],page:url,captured_at:new Date().toISOString()})).filter(p=>p.url)
    : [...d.querySelectorAll('.galleryview__item')].map(e=>({url:abs(e.querySelector('.galleryview__name-link')?.getAttribute('href'),url),title:clean(e.querySelector('.galleryview__name-link')),
      mpn:clean(e.querySelector('.galleryview__mpn')),price_text:clean(e.querySelector('.price')),availability:e.querySelector('.availability')?.getAttribute('aria-label'),
      specifications:Object.fromEntries([...e.querySelectorAll('dt')].map(t=>[clean(t),clean(t.nextElementSibling)])),series:[series],page:url,captured_at:new Date().toISOString()})).filter(p=>p.url);
  const detail = (d,url) => {
    let gallery=[];
    if(config.adapter==='router-switch'){
      for(const s of d.querySelectorAll('script[type="text/x-magento-init"]')){
        if(!s.textContent.includes('mage/gallery/gallery'))continue;
        for(const value of Object.values(JSON.parse(s.textContent)))if(value?.['mage/gallery/gallery']?.data)gallery=value['mage/gallery/gallery'].data;
      }
      gallery=gallery.filter(g=>g.type==='image').map(g=>({source_url:abs(g.full||g.img,url),position:g.position,caption:g.caption,isMain:g.isMain}));
    }else{
      const nodes=[...d.querySelectorAll('#main-swiper [data-pswp-src]')].sort((a,b)=>Number(a.getAttribute('data-swiper-slide-index'))-Number(b.getAttribute('data-swiper-slide-index')));
      const seen=new Set();gallery=nodes.filter(n=>{const u=n.getAttribute('data-pswp-src');if(seen.has(u))return false;seen.add(u);return true;}).map((n,i)=>({source_url:abs(n.getAttribute('data-pswp-src'),url),position:i+1}));
    }
    const tables=[...d.querySelectorAll('table')].map(t=>({heading:clean(t.previousElementSibling),rows:[...t.querySelectorAll('tr')].map(tr=>[...tr.children].filter(e=>/^(TH|TD)$/.test(e.tagName)).map(clean))}));
    return {url,title:clean(d.querySelector('h1')),gallery,gallery_order_verified:true,tables,
      specifications:Object.fromEntries([...d.querySelectorAll('dt')].map(t=>[clean(t),clean(t.nextElementSibling)])),
      price_elements:[...d.querySelectorAll('[class*="price"]')].filter(e=>!e.children.length).map(e=>({class:e.className,text:clean(e)})).filter(e=>e.text),
      captured_at:new Date().toISOString()};
  };
  try{
    const products=new Map();
    for(const target of config.targets){
      const root=new URL(target.url),queue=[root.href],visited=new Set();
      while(queue.length){
        const url=queue.shift(),key=canon(url);if(visited.has(key))continue;
        if(visited.size>=config.maxPages)throw Error('Page safety limit reached; catalogue incomplete');
        const d=canon(location.href)===key?document:await fetchDoc(url);
        const cards=catalogue(d,url,target.series);if(!cards.length)throw Error('No product cards; review page structure: '+url);
        visited.add(key);job.pages.push({url,count:cards.length,title:clean(d.querySelector('h1')),amount:clean(d.querySelector('.toolbar-amount'))});
        for(const p of cards){const k=canon(p.url);if(products.has(k)){const old=products.get(k);old.series=[...new Set([...old.series,...p.series])];}else products.set(k,p);}
        job.products=[...products.values()];
        const links=config.adapter==='router-switch'?[...d.querySelectorAll('a[href]')]:[...d.querySelectorAll('a.pagination__page--next')];
        for(const a of links){const raw=a.getAttribute('href');if(!raw)continue;const u=new URL(raw,url);
          if(u.origin!==root.origin||u.pathname!==root.pathname)continue;
          if(config.adapter==='router-switch'&&!u.searchParams.has('p'))continue;
          for(const name of new Set(root.searchParams.keys())){if(name==='p')continue;u.searchParams.delete(name);for(const value of root.searchParams.getAll(name))u.searchParams.append(name,value);}
          const next=canon(u.href);if(!visited.has(next)&&!queue.some(q=>canon(q)===next))queue.push(u.href);
        }
        message.textContent=job.pages.length+' pages; '+job.products.length+' products';checkpoint();
        if(job.stop)throw Error('Stopped by user');
      }
    }
    job.catalogue_complete=true;
    if(config.include){
      if(!Array.isArray(config.include)||config.include.some(u=>!products.has(canon(u))))throw Error('Selected detail URL not in this catalogue');
      for(const url of new Set(config.include.map(canon))){job.details.push(detail(await fetchDoc(url),url));message.textContent=job.details.length+'/'+config.include.length+' details';checkpoint();}
    }
    job.completed=true;
  }catch(e){job.errors.push(String(e.message));job.completed=false;}
  job.running=false;job.finished_at=new Date().toISOString();checkpoint();
  message.textContent=(job.completed?'Complete':'STOPPED')+'; '+job.products.length+' catalogue; '+job.details.length+' details';
})();
