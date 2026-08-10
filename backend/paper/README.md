# VisionAid Scientific Paper

## Compiling to PDF

### Option 1: Overleaf (Easiest)
1. Go to [overleaf.com](https://www.overleaf.com)
2. Create a new project → Upload Project
3. Upload `visionaid_paper.tex` and the `figures/` folder
4. Uncomment the `\includegraphics` lines in the `.tex` file (search for `% \begin{figure}`)
5. Click "Compile" — PDF is generated instantly

### Option 2: Local with MiKTeX (Windows)
```bash
# Install MiKTeX from https://miktex.org/download
# Then in this folder:
pdflatex visionaid_paper.tex
pdflatex visionaid_paper.tex  # run twice for references
```

### Option 3: Pandoc (Markdown → PDF)
If you convert to Markdown first:
```bash
pandoc visionaid_paper.md -o visionaid_paper.pdf --pdf-engine=xelatex
```

## Figures
All training figures from the YOLOv26 fine-tuning are in the `figures/` folder:
- `results.png` — Training/validation loss and metric curves
- `BoxPR_curve.png` — Precision-Recall curve (mAP@0.5 = 0.905)
- `confusion_matrix.png` — Full confusion matrix
- `labels.jpg` — Dataset class distribution
- `val_batch0_pred.jpg` — Sample predictions on validation set
- `val_batch0_labels.jpg` — Ground truth labels for validation batch

## Note on Figures in LaTeX
The figure inclusions are commented out in the `.tex` file (marked with `% NOTE:`).
To enable them:
1. Uncomment the `\begin{figure}` blocks
2. Update the paths to point to `figures/filename.png`
3. Recompile
