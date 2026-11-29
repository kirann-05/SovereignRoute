#!/bin/sh
# Refresh SHARE/: clearly named copies of the current report and slides. Build them first; this only copies.
set -eu
cd "$(dirname "$0")/.."
G=SHARE/1_Send_to_guide
T=SHARE/2_For_team_only
mkdir -p "$G" "$T"
cp report_final/main.pdf             "$G/Team93_Report_CSE.pdf"
cp report_final/main_cseai.pdf       "$G/Team93_Report_CSE-AI.pdf"
cp slides/SovereignRoute_EndSem.pdf    "$G/Team93_EndSem_Slides.pdf"
cp slides/SovereignRoute_EndSem.pptx   "$G/Team93_EndSem_Slides.pptx"
cp docs/review-final/dec1_pitch_and_qa.md "$T/Pitch_and_questions.md"
cp docs/study/results_2026-11-29.md       "$T/Study_results.md"
echo "SHARE/ refreshed"
