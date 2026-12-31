"""Fixed identities of this standalone synthetic pilot. No changes to an existing store."""
LABELS = {'ink':'助手甲', 'yue':'助手乙', 'star':'所有者', 'xi':'助手丙'}
MEMBERS = tuple(LABELS)
ASSISTANTS = tuple(k for k in MEMBERS if k!='star')
XI_READ = ('member_me','bay_help','memory_resume')
