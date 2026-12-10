from types import SimpleNamespace
from PIL import Image,ImageChops
from mingo.desktop import costume_frames as costumes
from mingo.desktop import shell,appearance,island_native

def visible_pixels(image):
    # WebP may change RGB underneath fully transparent pixels. Compare rendered
    # pixels on both backgrounds, plus alpha, rather than invisible RGB values.
    return tuple(Image.alpha_composite(Image.new('RGBA',image.size,bg),image).tobytes()
                 for bg in ('black','white')) + (image.getchannel('A').tobytes(),)

def test_all_roles_have_a_shared_neutral_frame_and_exact_final_still():
    data=costumes.manifest()
    assert set(data['roles'])==set(appearance.SKINS)
    neutral=Image.open(costumes.ROOT/'idle.webp').convert('RGBA')
    for role in data['roles']:
        first=costumes.frame(role,0)
        final=costumes.frame(role,data['frames']-1)
        still=Image.open(costumes.ROOT/f'{role}.webp').convert('RGBA')
        assert visible_pixels(first)==visible_pixels(neutral)
        assert visible_pixels(final)==visible_pixels(still)
        assert final.getchannel('A').getextrema()==(0,255)
        assert ImageChops.difference(first,final).getbbox()

def test_all_native_pairs_have_finite_continuous_tracks():
    roles=['idle',*costumes.manifest()['roles']];last=costumes.manifest()['frames']-1
    for source in roles:
        for target in roles:
            track=costumes.plan(source,last,target)
            assert 0<=track['duration']<=2.4
            assert costumes.pose(track,1)==(target,last if target!='idle' else 0)
            if source!='idle' and target!='idle' and source!=target:
                boundary=track['exit']/track['duration']
                left_role,left_index=costumes.pose(track,boundary-1e-8)
                right_role,right_index=costumes.pose(track,boundary)
                assert visible_pixels(costumes.frame(left_role,left_index))==visible_pixels(costumes.frame(right_role,right_index))

def test_native_mascot_scales_in_existing_hit_area_at_each_preference():
    for size in ['small','medium','large']:
        for scale in [1,1.5,2]:
            state={'skin':'performance','appearance':{'size':size},'text':''}
            image=island_native.render(state,scale)
            assert image.size==(round(140*scale),round(30*scale))
            assert image.getpixel((0,0))[3]==0
            assert island_native.hit(state,57,15)=='talk'

def panel(monkeypatch,delay=360):
    timers=[];events=[]
    class Timer:
        def __init__(self,seconds,callback):self.seconds=seconds;self.callback=callback;self.cancelled=False;timers.append(self)
        def start(self):pass
        def cancel(self):self.cancelled=True
    monkeypatch.setattr(shell.threading,'Timer',Timer)
    bar=shell.Bar.__new__(shell.Bar);bar.visible=True;bar.quitting=False
    bar._do=lambda name,fn:fn();bar._js=lambda payload:events.append('show');bar._open=lambda:None
    bar.on_visible=lambda visible:events.append(visible)
    bar.window=SimpleNamespace(evaluate_js=lambda js:delay,hide=lambda:events.append('hide'))
    return bar,timers,events

def test_native_close_waits_for_short_exit_and_reopen_invalidates_old_completion(monkeypatch):
    bar,timers,events=panel(monkeypatch)
    bar._hide();assert bar.visible and events==[] and timers[0].seconds==.36
    bar._show(None,False,None);timers[0].callback()
    assert bar.visible and 'hide' not in events and timers[0].cancelled
    bar._hide();timers[-1].callback()
    assert not bar.visible and events[-2:]==['hide',False]

def test_native_repeated_hide_does_not_stack_timers_and_reduced_motion_hides_immediately(monkeypatch):
    bar,timers,events=panel(monkeypatch)
    bar._hide();bar._hide();assert len(timers)==1
    bar,timers,events=panel(monkeypatch,0)
    bar._hide();assert not bar.visible and not timers and events==['hide',False]
