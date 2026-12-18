import{c as r,L as d,r as p,d as m,a as s,e as u,F as f,z as x,t as h,C as l,q as o,A as y}from"./index-DWyPIYgC.js";/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const F=r("ChevronDownIcon",[["path",{d:"m6 9 6 6 6-6",key:"qrunsl"}]]);/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const _=r("ChevronUpIcon",[["path",{d:"m18 15-6-6-6 6",key:"153udz"}]]);/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const S=r("CircleAlertIcon",[["circle",{cx:"12",cy:"12",r:"10",key:"1mglay"}],["line",{x1:"12",x2:"12",y1:"8",y2:"12",key:"1pkeuh"}],["line",{x1:"12",x2:"12.01",y1:"16",y2:"16",key:"4dfq90"}]]);/**
 * @license lucide-vue-next v0.475.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const w=r("SquareTerminalIcon",[["path",{d:"m7 11 2-2-2-2",key:"1lz0vl"}],["path",{d:"M11 13h4",key:"1p7l4v"}],["rect",{width:"18",height:"18",x:"3",y:"3",rx:"2",ry:"2",key:"1m3agn"}]]),q=d("trexDraft",()=>{const e=p(null);function t(n){e.value=JSON.parse(JSON.stringify(n))}function a(){const n=e.value;return e.value=null,n}return{draft:e,setDraft:t,consumeDraft:a}}),g={class:"flex items-center gap-2 text-xs"},v={class:"flex items-center gap-[2px] px-1 py-1 bg-[#0A0E14] border border-[#303B4C]"},b={class:"px-num-font text-[#E6EDF3] font-semibold whitespace-nowrap text-[11px]"},A=m({__name:"PixelBar",props:{percent:{},segments:{default:12},tone:{default:"green"},label:{default:""}},setup(e){const t=e,a=l(()=>Math.max(0,Math.min(100,Number(t.percent||0)))),n=l(()=>Math.round(a.value/100*t.segments)),i=l(()=>t.tone==="cyan"?"bg-[#29D9FF]":t.tone==="yellow"?"bg-[#FFD166]":t.tone==="red"?"bg-[#FF4D6D]":"bg-[#39FF88]");return(C,k)=>(o(),s("div",g,[u("div",v,[(o(!0),s(f,null,x(e.segments,c=>(o(),s("span",{key:c,class:y(["w-2 h-3 inline-block",c<=n.value?i.value:"bg-[#232C3A]"])},null,2))),128))]),u("span",b,h(e.label||`${a.value.toFixed(1)}%`),1)]))}});export{S as C,w as S,A as _,_ as a,F as b,q as u};
