"""
PDF Report Generator for Family Health Guardian.
Creates professional health reports for doctor visits.
"""

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from datetime import datetime
from typing import Dict, Any, List
from xml.sax.saxutils import escape
import io

from backend.core.trail import nice_date


class HealthReportGenerator:
    """Generate PDF health reports."""
    
    def __init__(self):
        """Initialize PDF generator."""
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()
    
    def _setup_custom_styles(self):
        """Setup custom paragraph styles."""
        # Title style
        self.styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#1f77b4'),
            spaceAfter=30,
            alignment=TA_CENTER
        ))
        
        # Section header style
        self.styles.add(ParagraphStyle(
            name='SectionHeader',
            parent=self.styles['Heading2'],
            fontSize=16,
            textColor=colors.HexColor('#2c5f8d'),
            spaceAfter=12,
            spaceBefore=12
        ))
        
        self.styles.add(ParagraphStyle(name='Small', parent=self.styles['Normal'], fontSize=9, leading=12, textColor=colors.HexColor('#444444')))
        
        # Footer style
        self.styles.add(ParagraphStyle(
            name='Footer',
            parent=self.styles['Normal'],
            fontSize=8,
            textColor=colors.grey,
            alignment=TA_CENTER
        ))
    
    def generate_report(
        self,
        patient: Dict[str, Any],
        medications: List[Dict[str, Any]],
        symptoms: List[Dict[str, Any]],
        timeline: List[Dict[str, Any]],
        start_date: str,
        end_date: str,
        for_doctor: Dict[str, Any] = None
    ) -> bytes:
        """Generate a complete health report PDF.
        
        Args:
            patient: Patient information
            medications: List of medications
            symptoms: List of symptoms
            timeline: Timeline events
            start_date: Report start date
            end_date: Report end date
            for_doctor: Open questions, what is taken and what was reported; becomes the first page
            
        Returns:
            PDF bytes
        """
        # Create PDF in memory
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        story = []
        
        if for_doctor:
            story.extend(self._create_doctor_page(patient, for_doctor))
        
        # Add title
        title = Paragraph("Family Health Guardian<br/>Health Report", self.styles['CustomTitle'])
        story.append(title)
        story.append(Spacer(1, 0.3*inch))
        
        # Add patient information section
        story.extend(self._create_patient_section(patient, start_date, end_date))
        story.append(Spacer(1, 0.2*inch))
        
        # Add medications section
        story.extend(self._create_medications_section(medications))
        story.append(Spacer(1, 0.2*inch))
        
        # Add symptoms section
        story.extend(self._create_symptoms_section(symptoms))
        story.append(Spacer(1, 0.2*inch))
        
        # Add timeline section
        story.extend(self._create_timeline_section(timeline))
        story.append(Spacer(1, 0.3*inch))
        
        # Add footer
        story.extend(self._create_footer())
        
        # Build PDF
        doc.build(story)
        
        # Get PDF bytes
        pdf_bytes = buffer.getvalue()
        buffer.close()
        
        return pdf_bytes
    
    def _create_doctor_page(self, patient: Dict[str, Any], data: Dict[str, Any]) -> List:
        """One page to hand over: what to ask, what is taken, what was reported."""
        text = lambda words, style='Normal': Paragraph(escape(words), self.styles[style])  # noqa: E731
        elements = [text(f"For the doctor: {patient.get('name', '')}", 'Heading1'), text("Questions from the family", 'SectionHeader')]
        waiting = [q for q in data["questions"] if q["state"] == "open"]
        for n, q in enumerate(waiting, 1):
            elements.append(Paragraph(f"<b>{n}. {escape(q['title'])}</b>{' ' + escape(q['question']) if q['question'] else ''}", self.styles['Normal']))
            elements.extend(Paragraph(f"&nbsp;&nbsp;&nbsp;&nbsp;{escape(c)}", self.styles['Small']) for c in q["chain"])
            elements.append(Spacer(1, 0.08*inch))
        if not waiting:
            elements.append(text(data["nothing"]))
        elements.append(text("Taking now", 'SectionHeader'))
        elements.extend(text(f"- {m}") for m in data["taking"] or ["Nothing recorded"])
        elements.append(text(f"Reported since the last visit ({nice_date(data['since'])})" if data["since"] else "Reported in the last 30 days", 'SectionHeader'))
        elements.extend(text(f"- {r['name']}, {r['times']} time{'s' if r['times'] > 1 else ''}") for r in data["reported"])
        if not data["reported"]:
            elements.append(text("Nothing recorded"))
        elements += [Spacer(1, 0.2*inch), text("Made from what the family saved. It may be incomplete. " + data["side_effects_note"], 'Small'), PageBreak()]
        return elements
    
    def _create_patient_section(
        self,
        patient: Dict[str, Any],
        start_date: str,
        end_date: str
    ) -> List:
        """Create patient information section."""
        elements = []
        
        # Section header
        header = Paragraph("Patient Information", self.styles['SectionHeader'])
        elements.append(header)
        
        # Patient details table
        data = [
            ['Name:', patient.get('name', 'N/A')],
            ['Age:', str(patient.get('age', 'N/A'))],
            ['Gender:', patient.get('gender', 'N/A')],
            ['Patient ID:', patient.get('id', 'N/A')],
            ['Report Period:', f"{start_date} to {end_date}"],
        ]
        
        # Add conditions if present
        conditions = patient.get('conditions', [])
        if conditions:
            conditions_str = ', '.join([c.get('name', '') for c in conditions])
            data.append(['Medical Conditions:', conditions_str])
        
        table = Table(data, colWidths=[2*inch, 4*inch])
        table.setStyle(TableStyle([
            ('FONT', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONT', (1, 0), (1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#2c5f8d')),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        
        elements.append(table)
        return elements
    
    def _create_medications_section(self, medications: List[Dict[str, Any]]) -> List:
        """Create medications section."""
        elements = []
        
        # Section header
        header = Paragraph("Current Medications", self.styles['SectionHeader'])
        elements.append(header)
        
        if not medications:
            no_meds = Paragraph("No medications recorded.", self.styles['Normal'])
            elements.append(no_meds)
            return elements
        
        # Medications table
        data = [['Medication', 'Dosage', 'Frequency', 'Purpose']]
        
        for med in medications:
            data.append([
                med.get('name', 'N/A'),
                med.get('dosage', 'N/A'),
                med.get('frequency', 'N/A'),
                med.get('purpose', 'N/A')
            ])
        
        table = Table(data, colWidths=[1.5*inch, 1.2*inch, 1.5*inch, 2*inch])
        table.setStyle(TableStyle([
            # Header row
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1f77b4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONT', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 11),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            # Data rows
            ('FONT', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('ALIGN', (0, 1), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 1), (-1, -1), 'TOP'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f2f6')]),
            ('TOPPADDING', (0, 1), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 8),
        ]))
        
        elements.append(table)
        return elements
    
    def _create_symptoms_section(self, symptoms: List[Dict[str, Any]]) -> List:
        """Create symptoms section."""
        elements = []
        
        # Section header
        header = Paragraph("Symptom Summary", self.styles['SectionHeader'])
        elements.append(header)
        
        if not symptoms:
            no_symptoms = Paragraph("No symptoms recorded during this period.", self.styles['Normal'])
            elements.append(no_symptoms)
            return elements
        
        # Calculate statistics
        total = len(symptoms)
        severity_counts = {}
        for s in symptoms:
            sev = s.get('severity', 'unknown')
            severity_counts[sev] = severity_counts.get(sev, 0) + 1
        
        # Summary paragraph
        summary_text = f"Total symptoms recorded: {total}<br/>"
        for severity, count in severity_counts.items():
            summary_text += f"{severity.capitalize()}: {count} | "
        summary_text = summary_text.rstrip(' | ')
        
        summary = Paragraph(summary_text, self.styles['Normal'])
        elements.append(summary)
        elements.append(Spacer(1, 0.1*inch))
        
        # Symptoms table (last 10)
        data = [['Date', 'Symptom', 'Severity', 'Context']]
        
        for symptom in symptoms[:10]:  # Last 10 symptoms
            timestamp = symptom.get('timestamp', 'N/A')
            if isinstance(timestamp, str) and 'T' in timestamp:
                date_part = timestamp.split('T')[0]
            else:
                date_part = str(timestamp)[:10] if timestamp else 'N/A'
            
            data.append([
                date_part,
                symptom.get('name', 'N/A'),
                symptom.get('severity', 'N/A'),
                symptom.get('context', 'N/A')[:30] + '...' if len(symptom.get('context', '')) > 30 else symptom.get('context', '')
            ])
        
        table = Table(data, colWidths=[1*inch, 1.5*inch, 1*inch, 2.7*inch])
        table.setStyle(TableStyle([
            # Header
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1f77b4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONT', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 11),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            # Data
            ('FONT', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f2f6')]),
            ('TOPPADDING', (0, 1), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
        ]))
        
        elements.append(table)
        return elements
    
    def _create_timeline_section(self, timeline: List[Dict[str, Any]]) -> List:
        """Create timeline section."""
        elements = []
        
        # Section header
        header = Paragraph("Recent Health Events", self.styles['SectionHeader'])
        elements.append(header)
        
        if not timeline:
            no_events = Paragraph("No events recorded during this period.", self.styles['Normal'])
            elements.append(no_events)
            return elements
        
        # Events table (last 15)
        data = [['Date', 'Type', 'Description']]
        
        for event in timeline[:15]:
            timestamp = event.get('timestamp', 'N/A')
            if isinstance(timestamp, str) and 'T' in timestamp:
                date_part = timestamp.split('T')[0]
            else:
                date_part = str(timestamp)[:10] if timestamp else 'N/A'
            
            event_type = event.get('type', 'N/A')
            
            # Get description from data
            data_obj = event.get('data', {})
            description = data_obj.get('description', '') or data_obj.get('name', '') or 'N/A'
            if len(description) > 50:
                description = description[:50] + '...'
            
            data.append([date_part, event_type, description])
        
        table = Table(data, colWidths=[1.2*inch, 1.2*inch, 3.8*inch])
        table.setStyle(TableStyle([
            # Header
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1f77b4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONT', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 11),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            # Data
            ('FONT', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f2f6')]),
            ('TOPPADDING', (0, 1), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
        ]))
        
        elements.append(table)
        return elements
    
    def _create_footer(self) -> List:
        """Create report footer."""
        elements = []
        
        # Divider
        elements.append(Spacer(1, 0.2*inch))
        
        # Footer text
        footer_text = f"Generated by Family Health Guardian on {datetime.now().strftime('%B %d, %Y at %I:%M %p')}<br/>" \
                     f"This report is for informational purposes only and should be reviewed with your healthcare provider."
        
        footer = Paragraph(footer_text, self.styles['Footer'])
        elements.append(footer)
        
        return elements
