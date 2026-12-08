export const can = (me: any, perm: string) => !!me?.permissions?.includes(perm)
