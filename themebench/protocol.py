"""IRB-27-2 protocol constants: research questions, stakeholder groups, interview questions
and the pre-defined (a priori) codebook used for deductive coding.

Author: Daniel Agbaji
"""

RQS = {
    "RQ3a": "Usefulness of the prototype's alerts, explanations and draft messages compared with current practice",
    "RQ3b": "What determines whether experts would trust and act on the outputs; transparency and evidence needed",
    "RQ3c": "Fit of the prototype, including the human-review step, with utility operations and customer-communication workflows",
    "RQ3d": "Organizational resources, controls and conditions needed to move the prototype to a governed internal pilot",
    "Context": "Background and current practice (not an RQ in itself)",
    "Cross": "Cross-cutting: improvements, anything else, referrals",
}

GROUPS = {
    "OPS": "Utility operations",
    "CUS": "Utility customer communication",
    "DATA": "Data and AI practice",
    "GOV": "Governance and risk",
    "ACAD": "Academic experts",
}
PLAN = {"OPS": (3, 4), "CUS": (2, 3), "DATA": (2, 3), "GOV": (2, 3), "ACAD": (1, 2)}

# (id, block, RQ, short text, keyword signature used to recognise the interviewer asking it)
QUESTIONS = [
    ("Q1", "B", "Context", "Current role and years of experience", ["current role", "how many years", "your role"]),
    ("Q2", "B", "Context", "Parts of work involving meter data, leaks, notifications, AI, governance", ["parts of your work", "meter data", "involve"]),
    ("Q3", "B", "Context", "Experience with AI or GenAI at work", ["experience", "generative ai tools at work", "ai tools"]),
    ("Q4", "B", "RQ3a", "How leaks are currently detected and communicated", ["currently detected", "how are possible leaks", "detected and communicated"]),
    ("C-A", "C", "RQ3a", "Scenario A: probable leak", ["scenario a", "first case", "overnight flow", "case one", "first scenario"]),
    ("C-B", "C", "RQ3a", "Scenario B: benign spike", ["scenario b", "second case", "second scenario", "pool", "one-day surge"]),
    ("C-C", "C", "RQ3b", "Scenario C: device fault", ["scenario c", "third case", "third scenario", "flat reads", "zero reads", "catch-up"]),
    ("Q5", "D1", "RQ3a", "Value added compared with current practice", ["what value", "value, if any", "would this prototype add"]),
    ("Q6", "D1", "RQ3a", "Most and least useful output", ["most useful", "least useful", "which of the three outputs"]),
    ("Q7", "D1", "RQ3a", "Situations where it is more trouble than it is worth", ["more trouble than", "worth"]),
    ("Q8", "D1", "RQ3a", "How pilot success would be judged", ["pilot", "succeeded", "judge whether"]),
    ("Q9", "D2", "RQ3b", "Trust in anomaly flags", ["trust the anomaly", "how far would you trust", "increase or decrease that trust"]),
    ("Q10", "D2", "RQ3b", "Explanations accurate to readings; unverifiable statements", ["accurately reflect", "could not verify", "unsupported"]),
    ("Q11", "D2", "RQ3b", "Information every explanation should include", ["every explanation include", "rely on it", "should include"]),
    ("Q12", "D2", "RQ3b", "Communicating uncertainty", ["uncertainty", "cannot classify"]),
    ("Q13", "D2", "RQ3b", "Testing or evidence expected before an internal pilot", ["testing or evidence", "before you would accept", "what evidence"]),
    ("Q14", "D2", "RQ3b", "Risks of GenAI-drafted customer notifications", ["risks", "draft customer notifications", "generative ai to draft"]),
    ("Q15", "D3", "RQ3c", "Where it fits in workflows; what must change", ["fit into existing", "workflows", "have to change"]),
    ("Q16", "D3", "RQ3c", "Who should review; acceptable time per case", ["who should review", "time per case", "approve each type"]),
    ("Q17", "D3", "RQ3c", "Is approve/edit/reject sufficient", ["approve, edit and reject", "sufficient", "add or remove"]),
    ("Q18", "D3", "RQ3c", "Conditions to relax human review", ["relaxed", "human-review requirement", "human review requirement"]),
    ("Q19", "D3", "RQ3c", "What staff need to learn", ["need to learn", "staff need", "review this prototype well"]),
    ("Q20", "D3", "RQ3c", "Ease of explaining the prototype", ["explain how this prototype works", "easy or difficult", "explain to staff"]),
    ("Q21", "D4", "RQ3d", "What is needed for a governed internal pilot", ["governed internal pilot", "need to have in place", "organization of this size"]),
    ("Q22", "D4", "RQ3d", "Reaction to the Paper 2 gap summary", ["earlier assessment", "strong in data architecture", "match the gaps", "weak in ai strategy"]),
    ("Q23", "D4", "RQ3d", "Essential data-governance and privacy controls", ["data-governance", "data governance", "privacy controls", "essential before"]),
    ("Q24", "D4", "RQ3d", "External provider or local hosting", ["external provider", "hosted locally", "trade-offs"]),
    ("Q25", "D4", "RQ3d", "Accountability when an output is wrong", ["accountability", "turns out to be wrong"]),
    ("Q26", "D4", "RQ3d", "Cost to sustain; who bears it", ["what would it cost", "sustain this prototype", "bear these costs"]),
    ("Q27", "D4", "RQ3d", "Regulations, standards, requirements", ["regulations", "standards", "utility requirements"]),
    ("Q28", "D5", "Cross", "Three changes before a pilot", ["change three things", "three things"]),
    ("Q29", "D5", "Cross", "Anything not discussed", ["anything else", "haven't discussed", "haven’t discussed"]),
    ("Q30", "D5", "Cross", "Referrals", ["anyone else", "should be invited", "relevant expertise"]),
]
QUESTION_IDS = [q[0] for q in QUESTIONS]
QUESTION_RQ = {q[0]: q[2] for q in QUESTIONS}

# A priori codebook: (code, rq, definition, keywords for suggestions)
CODEBOOK = [
    ("A1 Faster detection", "RQ3a", "Prototype would detect leaks sooner than current practice", ["faster", "sooner", "quicker", "speed", "days", "hours", "earlier"]),
    ("A2 Staff-time saving", "RQ3a", "Reduces staff effort in investigation or communication", ["staff time", "save time", "effort", "manual", "workload", "hours"]),
    ("A3 Customer-experience benefit", "RQ3a", "Improves customer experience or satisfaction", ["customer experience", "customers would", "satisfaction", "complaint", "proactive"]),
    ("A4 Water-loss reduction", "RQ3a", "Reduces water loss or non-revenue water", ["water loss", "non-revenue", "nrw", "lost water", "gallons"]),
    ("A5 Flag most useful", "RQ3a", "Anomaly flag judged the most useful output", ["flag is", "the flag", "alert is the most", "anomaly flag"]),
    ("A6 Explanation most useful", "RQ3a", "Explanation judged the most useful output", ["explanation is", "the explanation", "explanation would"]),
    ("A7 Draft message most useful", "RQ3a", "Draft customer message judged the most useful output", ["draft message", "the message", "notification is"]),
    ("A8 Least useful output", "RQ3a", "An output judged least useful", ["least useful", "least valuable", "would not use", "wouldn't use"]),
    ("A9 Over-alerting concern", "RQ3a", "Concern about alert volume, false positives or noise", ["too many", "volume", "false positive", "noise", "alert fatigue", "flood"]),
    ("A10 Exceptions: customers/seasons", "RQ3a", "Situations where prototype is more trouble than it is worth", ["summer", "irrigation", "season", "pool", "commercial", "large customers", "winter"]),
    ("A11 Pilot success measure", "RQ3a", "Named measure or threshold for pilot success", ["measure", "threshold", "percent", "kpi", "metric", "success", "accuracy rate"]),
    ("B1 Conditional trust in flag", "RQ3b", "Trust in flags depends on stated conditions", ["trust", "would trust", "confidence in", "depend"]),
    ("B2 Explanation accurate", "RQ3b", "Explanation judged consistent with readings", ["accurate", "matches", "reflects", "consistent with", "correct"]),
    ("B3 Unsupported statement noticed", "RQ3b", "Expert noticed a claim not supported by readings", ["not supported", "can't verify", "cannot verify", "made up", "hallucin", "where did that come from", "unsupported", "doesn't show"]),
    ("B4 Needs source readings", "RQ3b", "Explanation should show underlying readings", ["readings", "raw data", "show the data", "source", "the numbers"]),
    ("B5 Needs confidence/baseline", "RQ3b", "Explanation should include confidence or baseline comparison", ["confidence", "baseline", "compared with", "normal usage", "score"]),
    ("B6 Needs alternative causes", "RQ3b", "Explanation should list alternative causes", ["alternative", "other causes", "could also be", "might be", "rule out"]),
    ("B7 Uncertainty communication", "RQ3b", "How uncertainty or unclassifiable cases should be shown", ["uncertain", "not sure", "unknown", "cannot classify", "flag it for review", "low confidence"]),
    ("B8 Pre-pilot testing required", "RQ3b", "Evidence or tests expected before a pilot", ["historical", "back-test", "backtest", "validate", "test it", "false-positive rate", "evidence", "track record"]),
    ("B9 Risk: message tone/accuracy", "RQ3b", "Risk that AI-drafted customer messages are wrong in tone or content", ["tone", "wording", "wrong message", "misleading", "alarm", "scare"]),
    ("B10 Risk: liability/regulatory", "RQ3b", "Risk of liability or regulatory exposure from AI messages", ["liability", "liable", "lawsuit", "regulator", "legal", "puc", "commission"]),
    ("B11 Fault mistaken for leak", "RQ3b", "Scenario C: explanation did or did not distinguish meter fault from leak", ["meter fault", "device", "stuck", "dead meter", "catch-up", "catch up", "fault"]),
    ("C1 Workflow insertion point", "RQ3c", "Where the prototype would sit in current workflow", ["fit", "workflow", "work order", "dispatch", "queue", "step", "process"]),
    ("C2 Process change required", "RQ3c", "What would have to change in processes", ["would have to change", "change the process", "new step", "procedure", "sop"]),
    ("C3 Reviewer role named", "RQ3c", "Who should review or approve outputs", ["supervisor", "customer service", "billing", "analyst", "manager", "should review", "approve"]),
    ("C4 Review time per case", "RQ3c", "Acceptable time per case for review", ["minutes", "per case", "seconds", "time per"]),
    ("C5 Review design sufficient", "RQ3c", "Approve/edit/reject judged sufficient", ["sufficient", "enough", "fine as", "that works"]),
    ("C6 Review design addition", "RQ3c", "Addition or change to the review design proposed", ["add", "escalate", "defer", "snooze", "hold", "second reviewer", "comment field"]),
    ("C7 Conditions to relax review", "RQ3c", "Conditions under which human review could be relaxed", ["relax", "automatic", "auto-send", "without review", "after a while", "once it proves"]),
    ("C8 Review must not be relaxed", "RQ3c", "Human review should always remain", ["always", "never", "must review", "human in the loop", "not comfortable"]),
    ("C9 Training need", "RQ3c", "What staff would need to learn", ["train", "learn", "training", "understand how", "skills"]),
    ("C10 Explainability", "RQ3c", "Ease of explaining the prototype to staff, managers or customers", ["explain", "understand", "black box", "simple", "complicated"]),
    ("D1 Ownership/approval", "RQ3d", "Ownership and approval structure for a pilot", ["owner", "ownership", "sponsor", "sign-off", "sign off", "approval", "board", "council"]),
    ("D2 Data-governance control", "RQ3d", "Named data-governance or privacy control", ["minimization", "retention", "access control", "pii", "privacy", "anonymi", "de-identif", "governance"]),
    ("D3 Platform/hosting", "RQ3d", "Platform or hosting decision", ["hosted", "cloud", "on-prem", "on premise", "local", "azure", "aws", "vendor"]),
    ("D4 External provider preferred", "RQ3d", "External provider preferred for the GenAI component", ["external", "provider", "openai", "microsoft", "saas"]),
    ("D5 Local hosting preferred", "RQ3d", "Local hosting preferred for the GenAI component", ["locally", "in-house", "our own servers", "on-prem"]),
    ("D6 Evaluation/monitoring routine", "RQ3d", "Ongoing evaluation and monitoring", ["monitor", "monitoring", "evaluate", "audit", "review the results", "drift"]),
    ("D7 Skills gap", "RQ3d", "Skills or staffing gap for a pilot", ["don't have the staff", "skills", "expertise", "data scientist", "nobody", "hire"]),
    ("D8 Agrees with Paper 2 profile", "RQ3d", "Agrees with the Paper 2 strengths/gaps summary", ["that matches", "agree", "sounds right", "typical", "not surprised"]),
    ("D9 Disagrees with Paper 2 profile", "RQ3d", "Disagrees with or qualifies the Paper 2 summary", ["disagree", "not sure that", "i would say", "surprised", "actually"]),
    ("D10 Accountability", "RQ3d", "Where accountability sits when an output is wrong", ["accountab", "responsib", "whoever approved", "the utility is", "blame"]),
    ("D11 Cost/sustainment", "RQ3d", "Cost of sustaining after a pilot and who bears it", ["cost", "budget", "subscription", "maintenance", "pay for", "rate payers", "ratepayers"]),
    ("D12 Regulation/standard named", "RQ3d", "Regulation, standard or requirement named", ["regulation", "nist", "iso", "tceq", "epa", "state", "notification rules", "critical infrastructure"]),
    ("X1 Improvement suggested", "Cross", "Change proposed before a pilot", ["i would change", "improve", "would add", "should", "wish"]),
    ("X2 Current practice described", "Context", "How leaks are detected and communicated today", ["currently", "today", "right now", "we use", "call the customer", "high usage"]),
]
