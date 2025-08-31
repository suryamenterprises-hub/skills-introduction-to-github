from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash
import pandas as pd
import os
import pytesseract
import re
from pdf2image import convert_from_path

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MANUAL_MATCHING_FOLDER'] = 'manual_matching'
app.secret_key = 'supersecretkey'

# In-memory data store
app.invoices = []

@app.route('/')
def index():
    return render_template('index.html', invoices=app.invoices)

@app.route('/upload_excel', methods=['POST'])
def upload_excel():
    if 'excel_file' not in request.files:
        return redirect(url_for('index'))

    file = request.files['excel_file']
    if file.filename == '':
        return redirect(url_for('index'))

    if file and file.filename.endswith('.xlsx'):
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
        file.save(filepath)
        try:
            df = pd.read_excel(filepath)
            app.invoices = df.to_dict('records')
        except Exception as e:
            print(f"Error reading Excel file: {e}")
            flash("Could not parse the Excel file. Please ensure it is in the correct format.", "danger")
        return redirect(url_for('index'))

    return redirect(url_for('index'))

@app.route('/upload_pdf', methods=['POST'])
def upload_pdf():
    if 'pdf_file' not in request.files:
        return redirect(url_for('index'))

    file = request.files['pdf_file']
    if file.filename == '':
        return redirect(url_for('index'))

    if file and file.filename.endswith('.pdf'):
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
        file.save(filepath)

        # Extract text from PDF using OCR
        text = ''
        try:
            images = convert_from_path(filepath)
            for image in images:
                text += pytesseract.image_to_string(image)
        except Exception as e:
            print(f"Error processing PDF with OCR: {e}")
            # Move to manual matching if OCR fails
            manual_filepath = os.path.join(app.config['MANUAL_MATCHING_FOLDER'], file.filename)
            os.rename(filepath, manual_filepath)
            flash("Could not process PDF with OCR. Please match manually.", "danger")
            return redirect(url_for('index'))

        # Find invoice number
        invoice_number_match = re.search(r"(?:Invoice|Vch) No\.\s*(\S+)", text, re.IGNORECASE)

        if invoice_number_match:
            invoice_number = invoice_number_match.group(1)
            new_filename = f"{invoice_number.replace('/', '-')}.pdf"
            new_filepath = os.path.join(app.config['UPLOAD_FOLDER'], new_filename)

            # Check for duplicates before renaming
            for invoice in app.invoices:
                if str(invoice.get('Vch No.')) == invoice_number and 'pdf_path' in invoice:
                    flash(f"Invoice {invoice_number} has already been matched with a PDF.", "warning")
                    os.remove(filepath) # remove the newly uploaded file
                    return redirect(url_for('index'))

            os.rename(filepath, new_filepath)

            # Match with existing invoices
            for invoice in app.invoices:
                if str(invoice.get('Vch No.')) == invoice_number:
                    invoice['pdf_path'] = new_filename
                    flash(f"Successfully matched invoice {invoice_number} with the uploaded PDF.", "success")
                    break
        else:
            # Move to manual matching folder if no invoice number found
            manual_filepath = os.path.join(app.config['MANUAL_MATCHING_FOLDER'], file.filename)
            os.rename(filepath, manual_filepath)

    return redirect(url_for('index'))

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/manual_match')
def manual_match():
    unmatched_pdfs = os.listdir(app.config['MANUAL_MATCHING_FOLDER'])
    unmatched_invoices = [inv for inv in app.invoices if 'pdf_path' not in inv]
    return render_template('manual_match.html', unmatched_pdfs=unmatched_pdfs, unmatched_invoices=unmatched_invoices)

@app.route('/perform_manual_match', methods=['POST'])
def perform_manual_match():
    pdf_filename = request.form['pdf_filename']
    invoice_number = request.form['invoice_number']

    # Update invoice
    for invoice in app.invoices:
        if str(invoice.get('Vch No.')) == invoice_number:
            invoice['pdf_path'] = f"{invoice_number.replace('/', '-')}.pdf"
            break

    # Move and rename file
    old_filepath = os.path.join(app.config['MANUAL_MATCHING_FOLDER'], pdf_filename)
    new_filepath = os.path.join(app.config['UPLOAD_FOLDER'], f"{invoice_number.replace('/', '-')}.pdf")
    os.rename(old_filepath, new_filepath)

    return redirect(url_for('manual_match'))

if __name__ == '__main__':
    if not os.path.exists(app.config['UPLOAD_FOLDER']):
        os.makedirs(app.config['UPLOAD_FOLDER'])
    if not os.path.exists(app.config['MANUAL_MATCHING_FOLDER']):
        os.makedirs(app.config['MANUAL_MATCHING_FOLDER'])
    app.run(debug=True)
