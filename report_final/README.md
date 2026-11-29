# The current report (sources)

* `main.tex` builds `main.pdf` (CSE, course 20ECSW401). `main_cseai.tex` builds `main_cseai.pdf` (CSE-AI, course 22ECAW401).
* Department, head of department and course code are set once, near the top of `main.tex`.
* Text is in `chapters/` and `sections/`. Both are needed.
* Build: `../tools/bin/tectonic main.tex`
* Then run `../scripts/make_share.sh` to refresh the copies in `../SHARE/`.
