import streamlit as st,pandas as pd
from pathlib import Path
R=Path(__file__).parent
ev=pd.read_csv(R/"data/events.csv",parse_dates=["event_time"]);truth=pd.read_csv(R/"data/truth.csv");rr=pd.read_csv(R/"data/reference_relationships.csv");bp=pd.read_csv(R/"data/batch_parents.csv");bc=pd.read_csv(R/"data/batch_children.csv");be=pd.read_csv(R/"data/batch_child_events.csv",parse_dates=["event_time"]);ss=pd.read_csv(R/"data/settlements.csv");sa=pd.read_csv(R/"data/settlement_allocations.csv")
def derive(g,pattern):
 codes=set(g.event_code)
 if "SUSPENSE_POSTED" in codes:return "DIRECT_TO_SUSPENSE"
 if "TERMINAL_EVIDENCE_CONFIRMED" in codes:return "COMPLETED_WITH_TRIGGERS" if pattern=="multi" else "COMPLETION_CONFIRMED"
 if "CLOSED" in codes:return "CLOSED_NOT_COMPLETION_CONFIRMED"
 return "IN_FLIGHT"
v=truth.copy();v["current_state"]=[derive(ev[ev.journey_id==r.journey_id],r.pattern) for _,r in v.iterrows()]
def decision_timeline(g):
 g=g.sort_values("event_time").reset_index(drop=True); rows=[]; trig=0; active=""
 mapping={
 "INSTRUCTION_RECEIVED":("Instruction accepted into observable journey","VALIDATED",30),
 "VALIDATED":("Validation evidenced","SWIFT_SENT",60),
 "SWIFT_SENT":("Payment released externally","SETTLEMENT_OBSERVED or exception event",360),
 "REJECT_OR_RETURN":("Forward path interrupted by reject/return","REPAIR_INITIATED / resolution action",180),
 "REPAIR_INITIATED":("Repair process observed","RE_RELEASED",240),
 "RE_RELEASED":("Forward monitoring resumed after repair","SETTLEMENT_OBSERVED",360),
 "INVESTIGATION_OPENED":("Investigation path opened","REPAIR_COMPLETED / resolution evidence",360),
 "REPAIR_COMPLETED":("Investigation/repair resolved; forward monitoring resumes","SETTLEMENT_OBSERVED",360),
 "PARTIAL_SETTLEMENT":("Partial value observed; journey remains open","Remaining settlement / full settlement evidence",360),
 "SETTLEMENT_OBSERVED":("Settlement evidence observed","ACCOUNTING_POSTED",180),
 "ACCOUNTING_POSTED":("Accounting progression evidenced","TERMINAL_EVIDENCE_CONFIRMED",180),
 "CLOSED":("Operational closure observed; not sufficient for completion","TERMINAL_EVIDENCE_CONFIRMED",180),
 "SUSPENSE_POSTED":("Direct-to-Suspense / exception state observed","SUSPENSE RESOLUTION ACTION","CONDITIONAL"),
 "TERMINAL_EVIDENCE_CONFIRMED":("Terminal evidence confirms legitimate completion","NONE","NONE")}
 for i,r in g.iterrows():
  interp,nxt,win=mapping.get(r.event_code,("Event observed","Journey-specific next action","CONDITIONAL"))
  status="OBSERVED";tid="";resolution="";monitor="ACTIVE"
  if r.event_code=="SUSPENSE_POSTED":trig+=1;tid=f"TRG-{r.journey_id[-5:]}-{trig:02d}";status="EXCEPTION";monitor="EXCEPTION_MONITORING"
  elif r.event_code in ("REJECT_OR_RETURN","INVESTIGATION_OPENED"):trig+=1;tid=f"TRG-{r.journey_id[-5:]}-{trig:02d}";active=tid;status="PATH_INTERRUPTED";monitor="RESOLUTION_MONITORING"
  elif r.event_code in ("RE_RELEASED","REPAIR_COMPLETED") and active:tid=active;resolution="RESOLVED";active="";monitor="MONITORING_RESUMED"
  elif r.event_code=="TERMINAL_EVIDENCE_CONFIRMED":status="COMPLETION_CONFIRMED";monitor="TERMINAL"
  deadline="" if win in ("NONE","CONDITIONAL") else str(r.event_time+pd.Timedelta(minutes=int(win)))
  rows.append([r.event_time,r.event_code,interp,nxt,deadline,status,tid,resolution,monitor])
 return pd.DataFrame(rows,columns=["timestamp","observed_event","FinIQ_interpretation","next_expected_action","deadline_or_condition","status","trigger_id","resolution","monitoring_state"])
exp={"normal":"COMPLETION_CONFIRMED","multi":"COMPLETED_WITH_TRIGGERS","direct":"DIRECT_TO_SUSPENSE","closed_unconfirmed":"CLOSED_NOT_COMPLETION_CONFIRMED"};v["expected_state"]=v.pattern.map(exp);v["correct"]=v.current_state==v.expected_state
st.set_page_config(page_title="FinIQ Product 1 Stage 5.4",layout="wide");st.title("FinIQ Product 1 — Stage 5.4.1 Integrated Journey Intelligence");st.caption("Full transaction universe + relationship structures + visible next-action decision timelines")
p=st.sidebar.radio("Navigation",["Executive Control Room","Journey Explorer","Reference Spine","Batch Control","Settlement Relationships","Regression Scorecard"])
if p=="Executive Control Room":
 a,b,c,d=st.columns(4);a.metric("Journeys",len(v));b.metric("Subsets",v.subset.nunique());c.metric("Direct-to-Suspense",(v.current_state=="DIRECT_TO_SUSPENSE").sum());d.metric("Regression Match",f"{v.correct.mean()*100:.1f}%");st.dataframe(v,use_container_width=True,hide_index=True)
elif p=="Journey Explorer":
 j=st.selectbox("Journey",v.journey_id);g=ev[ev.journey_id==j].sort_values("event_time")
 st.subheader("Journey Evidence");st.dataframe(g,use_container_width=True,hide_index=True)
 st.subheader("FinIQ Decision Timeline");dt=decision_timeline(g);st.dataframe(dt,use_container_width=True,hide_index=True)
 st.write("Derived state:",v[v.journey_id==j].current_state.iloc[0])
 st.info("The Decision Timeline shows what FinIQ interprets from each observed event and the next action it expects. Exception events can interrupt the forward path, create a resolution expectation, and resume monitoring after resolution.")
elif p=="Reference Spine":
 j=st.selectbox("Journey",v.journey_id);st.dataframe(rr[rr.journey_id==j],use_container_width=True,hide_index=True)
elif p=="Batch Control":
 bid=st.selectbox("Batch",bp.batch_id);x=bc[bc.batch_id==bid].copy();x["state"]=x.expected_outcome.map({"COMPLETED":"COMPLETION_CONFIRMED","DELAYED_THEN_COMPLETED":"COMPLETION_CONFIRMED_AFTER_TRIGGER","REJECTED_REPAIRED_COMPLETED":"COMPLETION_CONFIRMED_AFTER_REPAIR","DIRECT_TO_SUSPENSE":"DIRECT_TO_SUSPENSE"});done=x.state.str.startswith("COMPLETION").sum();st.metric("Parent State","BATCH_COMPLETION_CONFIRMED" if done==len(x) else "BATCH_OPEN_CHILD_EXCEPTIONS");st.write(f"{done}/{len(x)} children completion-confirmed");st.dataframe(x,use_container_width=True,hide_index=True);cid=st.selectbox("Inspect child",x.child_id);st.dataframe(be[be.child_id==cid],use_container_width=True,hide_index=True)
elif p=="Settlement Relationships":
 typ=st.radio("Relationship",["Split / Partial — one to many","Aggregated — many to one"])
 if typ.startswith("Split"):
  tid=st.selectbox("Transaction",sa[sa.relationship_type=="ONE_TO_MANY"].transaction_id.unique());x=sa[sa.transaction_id==tid].merge(ss,on="settlement_id");st.metric("Settlement Components",len(x));st.metric("Cumulative Allocated",f"{x.allocated_amount.sum():,.2f}");st.dataframe(x,use_container_width=True,hide_index=True)
 else:
  sid=st.selectbox("Settlement",sa[sa.relationship_type=="MANY_TO_ONE"].settlement_id.unique());x=sa[sa.settlement_id==sid].merge(ss,on="settlement_id");st.metric("Transactions",len(x));st.metric("Settlement Total",f"{x.settlement_amount.iloc[0]:,.2f}");st.metric("Allocated Total",f"{x.allocated_amount.sum():,.2f}");st.dataframe(x,use_container_width=True,hide_index=True)
else:
 a,b,c=st.columns(3);a.metric("State Matches",int(v.correct.sum()));b.metric("State Mismatches",int((~v.correct).sum()));c.metric("False Completions",int(((v.current_state.str.contains("COMPLETION"))&(~v.expected_state.str.contains("COMPLETION"))).sum()));st.dataframe(v[~v.correct],use_container_width=True,hide_index=True);st.info("Stage 5.4 regression checks the integrated synthetic universe. Preserve Stage 5.2 Fix separately as the evidence-aware validated core baseline.")
st.caption("Synthetic/reference demonstration • not production performance claims • Product 2 out of scope")
