from django.contrib import admin
from django.contrib.messages import error, success
from django.db.models import Avg, F
from django.forms import ModelForm, NumberInput, ValidationError
from django.utils.html import format_html
from .models import Course, Enrollment, UserProfile, Comment
from django.contrib.auth.models import User

class ScoreInput(NumberInput):
    def __init__(self, attrs=None):
        default_attrs = {
            'class': 'score-input',
            'min': '0',
            'max': '100',
            'step': '0.01',
            'style': 'width: 80px;'
        }
        if attrs:
            default_attrs.update(attrs)
        super().__init__(default_attrs)

class EnrollmentForm(ModelForm):
    class Meta:
        model = Enrollment
        fields = ['student', 'midterm_score', 'final_score']
        widgets = {
            'midterm_score': ScoreInput(),
            'final_score': ScoreInput()
        }

class EnrollmentInline(admin.TabularInline):
    model = Enrollment
    form = EnrollmentForm
    extra = 1
    verbose_name = "學生成績"
    verbose_name_plural = "學生成績"
    
    fields = ('student', 'midterm_score', 'final_score', 'get_average_score')
    readonly_fields = ('get_average_score',)
    
    def get_average_score(self, obj):
        if obj and hasattr(obj, 'get_average_score'):
            avg = obj.get_average_score()
            if avg is not None:
                return format_html('<strong>{:.1f}</strong>', avg)
        return '-'
    get_average_score.short_description = '平均'

    def has_change_permission(self, request, obj=None):
        return True

    def has_add_permission(self, request, obj=None):
        return True

    def has_delete_permission(self, request, obj=None):
        return True

class CourseAdmin(admin.ModelAdmin):
    list_display = ('course_code', 'course_name', 'teacher', 'get_student_count', 'get_course_average')
    search_fields = ('course_code', 'course_name', 'teacher')
    ordering = ('course_code',)
    inlines = [EnrollmentInline]
    
    def get_student_count(self, obj):
        return obj.students.count()
    get_student_count.short_description = '修課人數'
    
    def get_course_average(self, obj):
        avg = obj.enrollment_set.exclude(
            midterm_score__isnull=True,
            final_score__isnull=True
        ).annotate(
            avg_score=((F('midterm_score') + F('final_score')) / 2)
        ).aggregate(Avg('avg_score'))['avg_score__avg']
        
        if avg is not None:
            return format_html('<strong>{:.1f}</strong>', avg)
        return '-'
    get_course_average.short_description = '班平均'

    def has_change_permission(self, request, obj=None):
        return True

    def has_add_permission(self, request):
        return True

    def has_delete_permission(self, request, obj=None):
        return True

class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('course', 'student', 'midterm_score', 'final_score', 'get_average_display')
    list_filter = ('course', 'student')
    search_fields = ('course__course_name', 'course__course_code', 'student__username')
    ordering = ('course__course_code', 'student__username')
    form = EnrollmentForm
    
    def get_average_display(self, obj):
        if obj.get_average_score():
            return format_html('<strong>{:.1f}</strong>', obj.get_average_score())
        return '-'
    get_average_display.short_description = '平均'

    def has_change_permission(self, request, obj=None):
        return True

    def has_add_permission(self, request):
        return True

    def has_delete_permission(self, request, obj=None):
        return True

class CourseForm(ModelForm):
    class Meta:
        model = Course
        fields = '__all__'

    def clean_course_code(self):
        code = self.cleaned_data['course_code']
        if not code.isalnum():  # 確保課程代碼只包含字母和數字
            raise ValidationError('課程代碼只能包含字母和數字')
        return code

class CourseAdmin(admin.ModelAdmin):
    form = CourseForm
    inlines = [EnrollmentInline]
    list_display = ('course_code', 'course_name', 'teacher', 'get_student_count', 'get_course_average')
    search_fields = ('course_code', 'course_name', 'teacher')
    ordering = ('course_code',)
    
    def get_student_count(self, obj):
        return obj.students.count()
    get_student_count.short_description = '選修人數'
    
    def get_course_average(self, obj):
        enrollments = obj.enrollment_set.all()
        valid_scores = [e.get_average_score() for e in enrollments if e.get_average_score()]
        if valid_scores:
            avg = sum(valid_scores) / len(valid_scores)
            return format_html(f'<b>{avg:.2f}</b>')
        return '-'
    get_course_average.short_description = '課程平均'

class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('course', 'student', 'midterm_score', 'final_score', 'get_average_display')
    list_filter = ('course', 'student')
    search_fields = ('course__course_name', 'course__course_code', 'student__username')
    ordering = ('course__course_code', 'student__username')
    
    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if form.base_fields.get('midterm_score'):
            form.base_fields['midterm_score'].widget.attrs.update({
                'min': '0',
                'max': '100',
                'step': '0.01'
            })
        if form.base_fields.get('final_score'):
            form.base_fields['final_score'].widget.attrs.update({
                'min': '0',
                'max': '100',
                'step': '0.01'
            })
        return form
    
    def get_average_display(self, obj):
        avg = obj.get_average_score()
        if avg:
            return format_html('<b>{:.2f}</b>', avg)
        return '-'
    get_average_display.short_description = '平均分數'
    
    def save_model(self, request, obj, form, change):
        try:
            if obj.midterm_score is not None and (obj.midterm_score < 0 or obj.midterm_score > 100):
                error(request, '期中考分數必須在0到100之間')
                return
            if obj.final_score is not None and (obj.final_score < 0 or obj.final_score > 100):
                error(request, '期末考分數必須在0到100之間')
                return
            super().save_model(request, obj, form, change)
            success(request, '成績已成功儲存')
        except Exception as e:
            error(request, f'儲存失敗：{str(e)}')

admin.site.register(Course, CourseAdmin)
admin.site.register(Enrollment, EnrollmentAdmin)

class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'get_avatar_preview')
    list_filter = ('role',)
    search_fields = ('user__username', 'user__first_name')
    
    def get_avatar_preview(self, obj):
        if obj.avatar:
            return format_html('<img src="{}" width="50" height="50" style="border-radius: 50%;"/>', obj.avatar.url)
        return '-'
    get_avatar_preview.short_description = '頭像預覽'

class CommentAdmin(admin.ModelAdmin):
    list_display = ('user', 'course', 'get_content_preview', 'created_at', 'updated_at')
    list_filter = ('course', 'created_at')
    search_fields = ('user__username', 'course__course_name', 'content')
    readonly_fields = ('created_at', 'updated_at')
    
    def get_content_preview(self, obj):
        if len(obj.content) > 50:
            return obj.content[:50] + '...'
        return obj.content
    get_content_preview.short_description = '留言內容預覽'

admin.site.register(UserProfile, UserProfileAdmin)
admin.site.register(Comment, CommentAdmin)