#!/usr/bin/env python3
"""
Mescla múltiplos arquivos PDF em um único arquivo usando PyPDF2
"""
import sys
import glob
from pathlib import Path
from PyPDF2 import PdfMerger

def merge_pdfs(input_files, output_path):
    print(f"Merging {len(input_files)} PDF files...")
    
    if not input_files:
        print("No PDF files found!")
        return False
    
    print(f"Found {len(input_files)} PDF files")
    
    merger = PdfMerger()
    
    for pdf_file in sorted(input_files):
        print(f"Adding: {pdf_file}")
        merger.append(pdf_file)
    
    merger.write(output_path)
    merger.close()
    
    print(f"PDFs merged successfully: {output_path}")
    return True

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python merge_pdfs.py <file1.pdf> <file2.pdf> ... <output.pdf>")
        print("Example: python merge_pdfs.py temp_slides/slide_1.pdf temp_slides/slide_2.pdf temp_slides/slide_3.pdf temp_slides/slide_4.pdf final.pdf")
        sys.exit(1)
    
    input_files = sys.argv[1:-1]
    output_path = sys.argv[-1]
    
    merge_pdfs(input_files, output_path)
