from docx import Document
from docx.shared import Inches, Pt, RGBColor

doc = Document()
sec = doc.sections[0]
sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)
styles = doc.styles
normal = styles['Normal']
normal.font.name = 'Calibri'; normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(6); normal.paragraph_format.line_spacing = 1.1
for name, size, color, before, after in [('Heading 1',16,'2E74B5',16,8),('Heading 2',13,'2E74B5',12,6)]:
    s=styles[name]; s.font.name='Calibri'; s.font.size=Pt(size); s.font.bold=True; s.font.color.rgb=RGBColor.from_string(color)
    s.paragraph_format.space_before=Pt(before); s.paragraph_format.space_after=Pt(after)
p=doc.add_paragraph(); p.paragraph_format.space_after=Pt(3)
r=p.add_run('Gitee Git Push Authentication Troubleshooting'); r.font.name='Calibri'; r.font.size=Pt(22); r.font.bold=True; r.font.color.rgb=RGBColor(11,37,69)
p=doc.add_paragraph('Diagnosis and recovery steps for the repository init4fh', style='Subtitle')
p.runs[0].font.color.rgb=RGBColor(85,85,85)
doc.add_heading('Current diagnosis', level=1)
doc.add_paragraph('The push failed because Gitee rejected the SSH authentication request:')
p=doc.add_paragraph(); p.paragraph_format.left_indent=Inches(.25); p.add_run('git@gitee.com: Permission denied (publickey).').font.name='Courier New'
doc.add_paragraph('Configured remote:')
p=doc.add_paragraph(); p.paragraph_format.left_indent=Inches(.25); p.add_run('git@gitee.com:a136z15/init4fh.git').font.name='Courier New'
doc.add_paragraph('A local RSA key exists at ~/.ssh/id_rsa, but it may not be registered in the Gitee account a136z15. The branch is ahead of origin/master by two commits.')
doc.add_heading('Recommended fix', level=1)
steps=[('Copy the public key','pbcopy < ~/.ssh/id_rsa.pub'),('Register it in Gitee','Open Gitee → Settings → SSH Keys → Add SSH Key, then paste the copied key.'),('Load the key if needed','eval "$(ssh-agent -s)"\nssh-add ~/.ssh/id_rsa'),('Test authentication','ssh -T git@gitee.com'),('Retry the push','git push origin master')]
for title,text in steps:
    p=doc.add_paragraph(style='List Number'); p.paragraph_format.space_after=Pt(6); p.add_run(title+': ').bold=True
    rr=p.add_run(text); rr.font.name='Courier New' if text.startswith(('pbcopy','ssh -T','git push','eval')) else 'Calibri'
doc.add_heading('If the error continues', level=1)
for t in ['Confirm that the key was added to Gitee account a136z15.','Confirm that a136z15 owns init4fh or has write permission.','If SSH cannot resolve gitee.com, check network, VPN, or DNS settings.']:
    doc.add_paragraph(t, style='List Bullet')
doc.add_heading('Useful verification commands', level=1)
for cmd in ['git remote -v','ssh-add -l','ssh -G git@gitee.com | rg "^(user|hostname|identityfile) "']:
    p=doc.add_paragraph(); p.paragraph_format.left_indent=Inches(.25); p.add_run(cmd).font.name='Courier New'
doc.save('gitee_git_push_troubleshooting.docx')
