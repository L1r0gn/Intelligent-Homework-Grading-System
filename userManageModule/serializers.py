from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError

from .models import User
from .selectors import serializeClassInfo, serializeUserInfo  # noqa: F401  re-export for compatibility

__all__ = ['serializeUserInfo', 'serializeClassInfo', 'UserProfileUpdateSerializer']


class UserProfileUpdateSerializer(serializers.ModelSerializer):
    wx_nickName = serializers.CharField(required=False, max_length=128, label='姓名/昵称')
    phone = serializers.IntegerField(required=False, label='手机号')
    email = serializers.EmailField(required=False, label='邮箱')
    gender = serializers.ChoiceField(choices=User.genders_choices, required=False, label='性别')
    
    # Password change fields
    current_password = serializers.CharField(write_only=True, required=False, label='当前密码')
    new_password = serializers.CharField(write_only=True, required=False, label='新密码')
    confirm_password = serializers.CharField(write_only=True, required=False, label='确认新密码')

    class Meta:
        model = User
        fields = ['wx_nickName', 'phone', 'email', 'gender', 'current_password', 'new_password', 'confirm_password']

    def validate_phone(self, value):
        # Basic phone validation (China)
        s_value = str(value)
        if len(s_value) != 11 or not s_value.startswith('1'):
             raise serializers.ValidationError("请输入有效的11位手机号码")
        return value

    def validate(self, data):
        # Check if password change is requested
        if data.get('new_password') or data.get('confirm_password'):
            if not data.get('current_password'):
                raise serializers.ValidationError({"current_password": "修改密码需要提供当前密码"})
            
            # Verify current password
            user = self.instance
            if not user.check_password(data.get('current_password')):
                raise serializers.ValidationError({"current_password": "当前密码不正确"})
            
            # Check if new passwords match
            if data.get('new_password') != data.get('confirm_password'):
                raise serializers.ValidationError({"confirm_password": "两次输入的密码不一致"})
            
            # Validate password strength
            try:
                validate_password(data.get('new_password'), user)
            except DjangoValidationError as e:
                raise serializers.ValidationError({"new_password": list(e.messages)})
                
        return data

    def update(self, instance, validated_data):
        # Handle password update separately
        new_password = validated_data.pop('new_password', None)
        validated_data.pop('confirm_password', None)
        validated_data.pop('current_password', None)
        
        # Update other fields
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
            
        if new_password:
            instance.set_password(new_password)
            
        instance.save()
        return instance
