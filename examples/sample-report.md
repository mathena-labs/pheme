# Pheme report

Command: check
Target: examples
Findings: 4 critical, 1 high, 5 medium

Pheme is a defensive watch-and-warn tool. It reads public registry metadata and does not install packages. A finding is a warning about a name. It is not a claim that a maintainer did anything wrong.

## CRITICAL  PHEME-SLOP-001  Name is a documented model hallucination

react-codeshift is in Pheme's slopsquat corpus. A published agent skill told readers to run "npx react-codeshift", a blend of jscodeshift and react-codemod. The project those write-ups say was usually meant is jscodeshift. The name is on the registry today, so an install would receive whatever is published there now. A corpus hit means verify the name. It does not mean the current publisher did anything wrong.

Evidence: Source: Socket, Slopsquatting glossary (https://socket.dev/glossary/slopsquatting).

Fix: Install the project the sources describe, not the hallucinated name, unless you have confirmed this is the package you want. The documented project is jscodeshift.

Location: `examples/package.json` line 8

## CRITICAL  PHEME-SLOP-001  Name is a documented model hallucination

huggingface-cli is in Pheme's slopsquat corpus. Models have been documented recommending "pip install huggingface-cli". The Hugging Face CLI ships inside huggingface_hub. The project those write-ups say was usually meant is huggingface_hub. The name is on the registry today, so an install would receive whatever is published there now. A corpus hit means verify the name. It does not mean the current publisher did anything wrong.

Evidence: Source: Socket, Slopsquatting glossary (https://socket.dev/glossary/slopsquatting).

Fix: Install the project the sources describe, not the hallucinated name, unless you have confirmed this is the package you want. The documented project is huggingface_hub.

Location: `examples/requirements.txt` line 5

## CRITICAL  PHEME-TYPO-001  Name is a near-miss of a popular package

openi is 1 edit from openai. Close names are a common typosquat shape. Confirm you meant openai before you install. It is on the registry, and it is new or barely downloaded. This is a warning about the name, not a statement about whoever publishes it.

Evidence: Compared with openai (1 edit from openai).

Fix: Install the popular package if that is what you meant. If you meant this name, confirm the project and pin a version.

Location: `examples/package.json` line 7

## CRITICAL  PHEME-TYPO-001  Name is a near-miss of a popular package

langchaib is 1 edit from langchain. Close names are a common typosquat shape. Confirm you meant langchain before you install. It is on the registry, and it is new or barely downloaded. This is a warning about the name, not a statement about whoever publishes it.

Evidence: Compared with langchain (1 edit from langchain).

Fix: Install the popular package if that is what you meant. If you meant this name, confirm the project and pin a version.

Location: `examples/requirements.txt` line 4

## HIGH  PHEME-MISSING-001  Package is not on the registry

totally-missing-ai-helper is not published on PyPI. A name that is not there yet is how a hallucinated dependency starts: whoever registers it later controls what an install of that name runs.

Evidence: PyPI lookup returned 404 for totally-missing-ai-helper.

Fix: Confirm the name against the project's own docs. If a model suggested it, find the real distribution before you install anything.

Location: `examples/requirements.txt` line 6

## MEDIUM  PHEME-DOWNLOADS-001  Package has very few recent downloads

openi reports 3 downloads in the last month on the npm downloads API. The threshold is 1000. A very small public download count is a reason to look closer. It is not a reputation score, and it says nothing about the maintainer.

Evidence: Last-month downloads: 3. Threshold: below 1000.

Fix: Confirm you meant this project. Read its source before you install it, and pin a version.

Location: `examples/package.json` line 7

## MEDIUM  PHEME-DOWNLOADS-001  Package has very few recent downloads

react-codeshift reports 80 downloads in the last month on the npm downloads API. The threshold is 1000. A very small public download count is a reason to look closer. It is not a reputation score, and it says nothing about the maintainer.

Evidence: Last-month downloads: 80. Threshold: below 1000.

Fix: Confirm you meant this project. Read its source before you install it, and pin a version.

Location: `examples/package.json` line 8

## MEDIUM  PHEME-DOWNLOADS-001  Package has very few recent downloads

langchaib reports 12 downloads in the last month on pypistats.org. The threshold is 1000. A very small public download count is a reason to look closer. It is not a reputation score, and it says nothing about the maintainer.

Evidence: Last-month downloads: 12. Threshold: below 1000.

Fix: Confirm you meant this project. Read its source before you install it, and pin a version.

Location: `examples/requirements.txt` line 4

## MEDIUM  PHEME-NEW-001  Package was published very recently

openi on npm was first published on 2026-11-22 (10 days ago). Pheme treats packages newer than 21 days as suspiciously new. A very new package has little history.

Evidence: First upload 2026-11-22. Threshold: newer than 21 days.

Fix: Pin a release you have reviewed, and wait for history if you do not know this project.

Location: `examples/package.json` line 7

## MEDIUM  PHEME-NEW-001  Package was published very recently

langchaib on PyPI was first published on 2026-11-30 (2 days ago). Pheme treats packages newer than 21 days as suspiciously new. A very new package has little history.

Evidence: First upload 2026-11-30. Threshold: newer than 21 days.

Fix: Pin a release you have reviewed, and wait for history if you do not know this project.

Location: `examples/requirements.txt` line 4

Gate: fail (--fail-on high)
