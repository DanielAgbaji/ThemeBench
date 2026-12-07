# Walkthrough with the sample file (synthetic data)

"Maria Lopez" and "Riverbend Water" are invented. The raw file is
`raw/Interview 2 - Maria Lopez.docx`; the key is `key/mapping.csv`.

## Step 1. De-identify (PowerShell, inside the themebench folder)

    python deidentify.py --mapping samples\walkthrough\key\mapping.csv --in samples\walkthrough\raw --out samples\walkthrough\deidentified --rename

Expected console line:

    Interview 2 - Maria Lopez.docx -> CUS-01.docx: Daniel Agbaji×10, Maria Lopez×10, Riverbend Water×1, <email>×1, <phone>×1 ...

Open `samples\walkthrough\deidentified\CUS-01.docx`: every turn now reads "Interviewer:" or "CUS-01:",
the employer is "[ORG]", and the e-mail and phone number are masked.

## Step 2. Start the app

    python -m streamlit run app.py

Sidebar: set the project file to a path on the approved drive, e.g.
`C:\Users\<you>\<approved drive>\project.tbdb`, and coder name `Daniel`.

## Step 3. Page 1: participant and import

Add participant: code `CUS-01`, group `CUS`, interview order `1`, recorded `Y`. Save.
Import: participant `CUS-01`, interviewer names `Interviewer`, upload `CUS-01.docx`, click Parse and import.
Message: "Imported 20 turns ... 18 turns tagged to a protocol question".

## Step 4. Page 3: code

Tick "Show participant turns only". Work down the turns. For the sample, sensible codes are:

| Turn | Tag  | Codes |
|------|------|-------|
| 5    | Q4   | X2 Current practice described |
| 7    | C-A  | B9 Risk: message tone/accuracy; C6 Review design addition |
| 9    | Q5   | A1 Faster detection; A3 Customer-experience benefit; A4 Water-loss reduction |
| 11   | Q6   | A5 Flag most useful; A8 Least useful output |
| 13   | Q9   | B1 Conditional trust in flag; B3 Unsupported statement noticed; B4 Needs source readings; B5 Needs confidence/baseline |
| 15   | Q14  | B9; B10 Risk: liability/regulatory; C8 Review must not be relaxed |
| 17   | Q16  | C3 Reviewer role named; C4 Review time per case |
| 19   | Q21  | D1 Ownership/approval; D3 Platform/hosting; D7 Skills gap; D11 Cost/sustainment |

Notice on turn 13 that the suggestion line offers "D12 Regulation/standard named [iso]" because the word
"comparison" contains "iso": suggestions are keyword matches, so ignore the wrong ones. Open the memo on turn 13
and write: "Caught the unsupported 'started Tuesday' claim unprompted: strong RQ3b evidence."

Turn 11 mentions wording approved by the city attorney, which no a-priori code covers. In the expander type
`C11 Message must match approved templates`, RQ `RQ3c`, click Create and apply. That is an inductive code.

## Step 5. Pages 4 and 6

Matrices: CUS-01 column shows one segment per code. Quotes: pick `B3 Unsupported statement noticed` to see turn 13.
Coverage: Question Log shows A for Q4, Q9, Q14, Q21 and S for the questions not asked in this short sample;
suggested RQ coverage is Direct for all four RQs for CUS-01; saturation shows 20 codes first appearing in interview 1.

## Step 6. Page 7: export

Write the Excel file next to the project. Open the "Quotes" sheet to see the excerpt table you will draw on for Paper 3.
