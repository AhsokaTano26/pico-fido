# FIDO Acrylic Enclosure Implementation Plan

> **For agentic workers:** Use inline execution for this mechanical artifact; preserve all existing firmware changes.

**Goal:** Deliver a manufacturable acrylic layer set and inspectable assembly model for an unheadered ESP32-S3 Zero with two touch lids.

**Architecture:** Six nominal 2 mm PMMA layers share a rounded 48 × 30 mm footprint and four M2 holes. FINAL user choice: lid A mounts TTP223 OUTSIDE the lid with a wire passage; lid B uses a 10 mm native-touch window, 14 mm copper electrode and insulating carrier. No guard variant is required. Both lids share the same base.

**Tech Stack:** Python, CadQuery/OpenCascade, DXF, STEP, SVG/HTML previews.

**Spec:** ../specs/2026-11-08-fido-acrylic-enclosure-design.md

## Global Constraints

- Preserve the user's firmware and SDK modifications; create only enclosure artifacts and these design records.
- No order submission, payment, supplier messages or claims of physical validation.
- All manufacturing dimensions in mm, 1:1 scale; no annotations on cutting layers.

## Review Focus

- Official STEP may contain duplicate/alternative assembly geometry: identify the board and physical components before using its bounding box.
- USB cable overmould may exceed the metal shell: keep the mouth open and document cable fit checks.
- Panel stock thickness and cut tolerance affect clamping: avoid interference fits and acrylic threads.
- External TTP223 module and wiring must not short the board or obstruct the antenna: separate adjustable mounting region, insulation and wire passage. Actual module dimensions remain a physical fit check.
- Transparent lid must preserve button access and LED visibility; no cover may hold BOOT down.

## Task 1: Reference and geometry baseline

- [x] Load official STEP, identify physical board/component positions, record exact coordinate transform and bounding boxes.
- [x] Create a source-backed geometry report and record any difference from nominal assumptions.

## Task 2: Layer set and assembly

- [x] Create `hardware/enclosure/generate.py` with shared parameters and independent panel definitions.
- [x] Generate six installed layers, both lid options and native electrode carrier as valid solids and 1:1 DXFs.
- [x] Verify hole alignment, connected panel material, board/component collisions and service access; narrow-web fabrication and actual hardware fit remain first-article checks.

## Task 3: Delivery and review

- [x] Export STEP, individual cut files, previews, BOM and assembly/manufacturing instructions.
- [x] Inspect rendered previews and run all geometry checks; correct preview contrast, annotation overlap and exploded-board placement.
- [x] Package only manufacturing files in the order bundle; retain previews and sources separately. Report physical validation limits.

## Completion record

- Generator run: 7 valid single solids, 7 closed mm DXFs, zero board/panel and panel/panel volume intersections for either lid; M2 holes align.
- Independent read-only review: no Critical or Important findings. All DXFs independently reimport as 2 mm solids with zero geometric difference from their STEP panels; ZIP contents match source cut files.
- Review qualifications: 1.4 mm locator web and approximately 0.11 mm nominal retaining overlap require stock/cut tolerance and soft-shim checks at first article. Exact module/cable/board fit, glue strength, touch/RF/ESD performance and manufacturing acceptance require real hardware/supplier validation.
- No firmware, SDK, git index or branch changes were made by this task.

## Follow-up: one-file panelized order

- [x] User requested a single drawing with >=2 mm between different pieces.
- [x] Added `hardware/enclosure/panelize.py`, preserving exact source part geometry.
- [x] All eight pieces fit a 129 x 99 mm envelope with actual minimum spacing 3 mm.
- [x] Reimported panelized DXF as eight valid 2 mm solids; symmetric volume difference from translated original STEP parts is zero; contours closed and mm units retained.
- [x] Added direct-upload DXF, panel preview, Chinese order notes, panelized ZIP; updated README and complete bundle.
