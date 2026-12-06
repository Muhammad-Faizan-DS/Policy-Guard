"""Exhaustive bounded windows and conservative aggregation of cited assessments."""


def windows(chunks,policy_text):
    # Leave room for the requirement, instructions, schema and provider output.
    budget=max(256,1600-len(policy_text.encode('utf-8')))
    parts=[]
    for chunk in chunks:
        start=0
        while start<len(chunk['text']):
            end=start;size=0
            while end<len(chunk['text']) and size+len(chunk['text'][end].encode('utf-8'))<=budget:
                size+=len(chunk['text'][end].encode('utf-8'));end+=1
            parts.append({**chunk,'text':chunk['text'][start:end],'start':start,'end':end})
            if end==len(chunk['text']):
                break
            # Preserve boundary context while advancing even for multibyte text.
            start=max(start+1,end-min(80,(end-start)//4))
    batches=[];batch=[];size=0
    for part in parts:
        length=len(part['text'].encode('utf-8'))
        if batch and (size+length>budget or len(batch)>=6):
            batches.append(batch);batch=[];size=0
        batch.append(part);size+=length
    if batch:
        batches.append(batch)
    return batches or [[]]


def aggregate(assessments):
    """Absence is global only after every supplied window was assessed."""
    classes={a['classification'] for a in assessments}
    classification=('conflicting' if 'conflicting' in classes else
        'unclear' if classes.intersection({'unclear','not_applicable'}) else
        'aligned' if 'aligned' in classes else 'missing')
    relevant=[a for a in assessments if a['classification']==classification] or assessments
    explanation=' '.join(dict.fromkeys(a['explanation'] for a in relevant))
    return {'classification':classification,'explanation':explanation,
        'source_ids':list(dict.fromkeys(identifier for a in relevant for identifier in a['source_ids']))}
