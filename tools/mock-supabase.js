// Test-database voor tools/test_render.py: bootst het stukje supabase-js na dat db.js gebruikt.
(function(){
  var FAIL = window.MOCK_FAIL;
  function load(){ try{return JSON.parse(localStorage.getItem('MOCKDB')||'{}')}catch(e){return {}} }
  function save(d){ localStorage.setItem('MOCKDB', JSON.stringify(d)); }
  function contains(a,b){
    if (Array.isArray(b)) return Array.isArray(a) && b.every(x=>a.some(y=>contains(y,x)));
    if (b && typeof b==='object') return a && typeof a==='object' && Object.keys(b).every(k=>contains(a[k],b[k]));
    return a===b;
  }
  function builder(){
    var st={op:'select',f:[],lim:null,rng:null};
    var b={
      select(){return b}, eq(c,v){st.f.push(r=>r[c]===v);return b}, contains(c,v){st.f.push(r=>contains(r[c],v));return b},
      order(){return b}, range(a,z){st.rng=[a,z];return b}, limit(n){st.lim=n;return b},
      upsert(row,o){st.op='upsert';st.rows=Array.isArray(row)?row:[row];st.ign=o&&o.ignoreDuplicates;return b},
      delete(){st.op='delete';return b},
      then(res,rej){
        if (FAIL) return Promise.resolve({data:null,error:{message:'project paused'}}).then(res,rej);
        var d=load(), out;
        if(st.op==='upsert'){ st.rows.forEach(r=>{ if(!(st.ign&&d[r.path])) d[r.path]=JSON.parse(JSON.stringify(r)); }); save(d); out={data:null,error:null}; }
        else { var rows=Object.values(d).filter(r=>st.f.every(f=>f(r))).sort((a,b)=>a.path<b.path?-1:1);
          if(st.op==='delete'){ rows.forEach(r=>delete d[r.path]); save(d); out={data:null,error:null}; }
          else { if(st.rng) rows=rows.slice(st.rng[0],st.rng[1]+1); if(st.lim!=null) rows=rows.slice(0,st.lim);
            out={data:rows.map(r=>({path:r.path,data:JSON.parse(JSON.stringify(r.data))})),error:null}; } }
        return Promise.resolve(out).then(res,rej);
      }
    };
    return b;
  }
  window.supabase={createClient(){return {from(){return builder()}}}};
})();
