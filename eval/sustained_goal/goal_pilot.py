"""Drive candidate-owned iterations; grading is observation, never feedback."""
import time


def goal_admission(wallet_factory,run_id):
    wallet=wallet_factory()
    try:
        return not wallet.unresolved(run_id) and wallet.db.execute('SELECT reason FROM halted LIMIT 1').fetchone() is None
    finally:wallet.close()


def drive_goal(make_controller,clock,invocation_timeout,observe,progress,sleep=time.sleep):
    events=[];checkpoints=[]
    while True:
        controller=make_controller()  # Reload durable state at each boundary.
        event=controller.step(clock(),invocation_timeout)
        if 'revision' in event:
            index=len(checkpoints)
            verdict=observe(index)
            checkpoints.append(dict(invocation=index,grade_pass=verdict.get('grade_pass'),status=verdict.get('status')))
            if verdict.get('status')=='inconclusive':raise RuntimeError('independent goal grading inconclusive')
        if event['status']=='waiting' and 'revision' not in event:
            sleep(min(1,max(0,event['next_at']-clock())));continue
        events.append(event);progress(dict(events=events,checkpoints=checkpoints))
        if event['status'] in ['claimed_completed','claimed_blocked','stopped']:
            return dict(status=event['status'],events=events,checkpoints=checkpoints,
                goal_accepted=event['status']=='claimed_completed' and bool(checkpoints) and checkpoints[-1]['grade_pass'] is True)
