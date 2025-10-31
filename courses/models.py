from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from django.core.exceptions import ValidationError

def validate_course_code(value):
    if len(value) > 10:
        raise ValidationError('課程代碼不能超過10個字元')
    if not (value.isalnum() or value.isdigit()):
        raise ValidationError('課程代碼只能包含字母和數字')

class Course(models.Model):
    course_code = models.CharField(
        max_length=10, 
        unique=True,
        validators=[validate_course_code],
        help_text='請輸入不超過10個字元的英文字母或數字'
    )
    course_name = models.CharField(
        max_length=100,
        help_text='請輸入課程名稱'
    )
    teacher = models.CharField(
        max_length=100,
        help_text='請輸入授課教師姓名'
    )
    students = models.ManyToManyField(User, through='Enrollment')

    def get_course_average(self):
        enrollments = self.enrollment_set.all()
        total_score = 0
        valid_count = 0
        
        for enrollment in enrollments:
            avg = enrollment.get_average_score()
            if avg is not None:
                total_score += float(avg)
                valid_count += 1
        
        return total_score / valid_count if valid_count > 0 else None

    # def __str__(self):
    #     return f"{self.course_code} - {self.course_name}"

    # class Meta:
    #     ordering = ['course_code']
    #     verbose_name = '課程'
    #     verbose_name_plural = '課程'

class Enrollment(models.Model):
    student = models.ForeignKey(
        User, 
        on_delete=models.CASCADE,
        verbose_name='學生'
    )
    course = models.ForeignKey(
        Course, 
        on_delete=models.CASCADE,
        verbose_name='課程'
    )
    midterm_score = models.FloatField(
        null=True, 
        blank=True,
        verbose_name='期中考成績',
        help_text='請輸入0-100之間的分數'
    )
    final_score = models.FloatField(
        null=True, 
        blank=True,
        verbose_name='期末考成績',
        help_text='請輸入0-100之間的分數'
    )

    def get_average_score(self):
        if self.midterm_score is not None and self.final_score is not None:
            return (self.midterm_score + self.final_score) / 2
        return None

    def clean(self):
        super().clean()
        if (self.midterm_score is not None and self.midterm_score < 0) or \
           (self.midterm_score is not None and self.midterm_score > 100):
            raise ValidationError({'midterm_score': '期中考成績必須在0到100之間'})
        if (self.final_score is not None and self.final_score < 0) or \
           (self.final_score is not None and self.final_score > 100):
            raise ValidationError({'final_score': '期末考成績必須在0到100之間'})

    # def __str__(self):
    #     return f"{self.course.course_code} - {self.student.username}"

    # class Meta:
    #     unique_together = ('student', 'course')
    #     ordering = ['course__course_code', 'student__username']
    #     verbose_name = '選課記錄'
    #     verbose_name_plural = '選課記錄'